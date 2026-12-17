from datetime import datetime, timedelta, timezone

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import llm
from app.connectors.registry import connectors
from app.core.deps import require_admin
from app.db import get_db
from app.models import ORG_TYPES, ROLES, ApiUsage, AuditLog, BulkJob, Conversation, Document, Message, Organization, Property, Report, RiskAssessment, User, Verification
from app.services.audit import audit

router = APIRouter(prefix="/admin", tags=["admin"])


class UserUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None


class OrgUpdate(BaseModel):
    plan: str | None = None
    monthly_quota: int | None = None
    org_type: str | None = None


@router.get("/stats")
def stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    count = lambda m: db.scalar(select(func.count()).select_from(m)) or 0  # noqa: E731
    since = datetime.now(timezone.utc) - timedelta(days=14)
    daily = db.execute(select(func.date_trunc("day", AuditLog.created_at).label("d"), func.count()).where(AuditLog.created_at >= since).group_by("d").order_by("d")).all()
    grades = db.execute(select(RiskAssessment.grade, func.count()).group_by(RiskAssessment.grade)).all()
    states = db.execute(select(Property.state, func.count()).group_by(Property.state).order_by(func.count().desc())).all()
    return {"users": count(User), "organizations": count(Organization), "properties": count(Property), "assessments": count(RiskAssessment),
            "reports": count(Report), "documents": count(Document), "conversations": count(Conversation), "bulk_jobs": count(BulkJob), "api_calls": count(ApiUsage),
            "activity_daily": [{"date": d.date().isoformat(), "count": n} for d, n in daily], "grades": dict(grades),
            "properties_by_state": [{"state": s, "count": n} for s, n in states], "ai_backend": llm.backend_name(),
            "connectors": [c.status() for c in connectors()]}


def _per_user(db: Session, since: datetime) -> dict[str, dict[str, int]]:
    """Activity counts per user since a date: lookups, reports, documents, BhuVani questions, owner checks."""
    out: dict[str, dict[str, int]] = {}

    def add(rows, key):
        for uid, n in rows:
            if uid:
                out.setdefault(uid, {}).__setitem__(key, n)

    add(db.execute(select(AuditLog.actor_id, func.count()).where(AuditLog.action == "property.retrieve", AuditLog.created_at >= since).group_by(AuditLog.actor_id)).all(), "lookups")
    add(db.execute(select(Report.user_id, func.count()).where(Report.created_at >= since).group_by(Report.user_id)).all(), "reports")
    add(db.execute(select(Document.user_id, func.count()).where(Document.created_at >= since).group_by(Document.user_id)).all(), "documents")
    add(db.execute(select(Conversation.user_id, func.count(Message.id)).join(Message, Message.conversation_id == Conversation.id)
                   .where(Message.role == "user", Message.created_at >= since).group_by(Conversation.user_id)).all(), "questions")
    add(db.execute(select(Verification.user_id, func.count()).where(Verification.created_at >= since).group_by(Verification.user_id)).all(), "owner_checks")
    return out


USAGE_KEYS = ("lookups", "reports", "documents", "questions", "owner_checks")


@router.post("/ai/check")
def ai_check(_: User = Depends(require_admin)):
    """Make two small live Gemini calls and report whether BhuVani can use Gemini."""
    return llm.check()


@router.get("/usage")
def usage(days: int = Query(30, ge=1, le=365), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Product usage for the admin dashboard: totals and daily trend for the window, active users,
    languages, the most active users, and each organisation's use of its monthly quota."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    day = lambda col: func.date_trunc("day", col)  # noqa: E731

    def daily(col, *where) -> dict[str, int]:
        d = day(col).label("d")
        return {x.date().isoformat(): n for x, n in db.execute(select(d, func.count()).where(*where).group_by(d)).all()}

    series = {
        "lookups": daily(AuditLog.created_at, AuditLog.action == "property.retrieve", AuditLog.created_at >= since),
        "assessments": daily(RiskAssessment.created_at, RiskAssessment.created_at >= since),
        "reports": daily(Report.created_at, Report.created_at >= since),
        "documents": daily(Document.created_at, Document.created_at >= since),
        "questions": daily(Message.created_at, Message.role == "user", Message.created_at >= since),
        "api_calls": daily(ApiUsage.created_at, ApiUsage.created_at >= since),
        "signups": daily(User.created_at, User.created_at >= since),
    }
    dates = [(since + timedelta(days=i + 1)).date().isoformat() for i in range(days)]
    active = lambda d: db.scalar(select(func.count()).select_from(User).where(User.last_login_at >= now - timedelta(days=d))) or 0  # noqa: E731

    per_user = _per_user(db, since)
    top_ids = sorted(per_user, key=lambda u: -sum(per_user[u].values()))[:10]
    names = {u.id: u for u in db.scalars(select(User).where(User.id.in_(top_ids)))} if top_ids else {}
    top = [{"id": uid, "name": names[uid].name, "email": names[uid].email, **{k: per_user[uid].get(k, 0) for k in USAGE_KEYS}}
           for uid in top_ids if uid in names]

    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    api_month = dict(db.execute(select(ApiUsage.org_id, func.count()).where(ApiUsage.created_at >= month_start).group_by(ApiUsage.org_id)).all())
    lookups_month = dict(db.execute(select(AuditLog.org_id, func.count()).where(AuditLog.action == "property.retrieve", AuditLog.created_at >= month_start)
                                    .group_by(AuditLog.org_id)).all())
    orgs = []
    for o in db.scalars(select(Organization).order_by(Organization.name)):
        used = api_month.get(o.id, 0) + lookups_month.get(o.id, 0)
        orgs.append({"id": o.id, "name": o.name, "plan": o.plan, "monthly_quota": o.monthly_quota, "api_calls": api_month.get(o.id, 0),
                     "lookups": lookups_month.get(o.id, 0), "used": used, "pct": round(100 * used / o.monthly_quota, 1) if o.monthly_quota else None})

    return {
        "days": days,
        "totals": {k: sum(v.values()) for k, v in series.items()},
        "daily": [{"date": d, **{k: series[k].get(d, 0) for k in series}} for d in dates],
        "active_users": {"day": active(1), "week": active(7), "month": active(30), "total": db.scalar(select(func.count()).select_from(User)) or 0},
        "languages": dict(db.execute(select(User.preferred_language, func.count()).group_by(User.preferred_language)).all()),
        "sign_in": {"password": db.scalar(select(func.count()).select_from(User).where(User.password_hash.is_not(None))) or 0,
                    "google_only": db.scalar(select(func.count()).select_from(User).where(User.password_hash.is_(None))) or 0},
        "top_users": top,
        "organizations": orgs,
    }


@router.get("/users.csv")
def users_csv(days: int = Query(30, ge=1, le=365), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Every user with their role, organisation, language and activity counts for the window, as CSV."""
    per_user = _per_user(db, datetime.now(timezone.utc) - timedelta(days=days))
    orgs = {o.id: o.name for o in db.scalars(select(Organization))}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "email", "role", "organisation", "language", "active", "created_at", "last_login_at", *[f"{k}_{days}d" for k in USAGE_KEYS]])
    for u in db.scalars(select(User).order_by(User.created_at)):
        w.writerow([_csv_safe(u.name), u.email, u.role, _csv_safe(orgs.get(u.org_id, "")), u.preferred_language, u.is_active, u.created_at.isoformat(),
                    u.last_login_at.isoformat() if u.last_login_at else "", *[per_user.get(u.id, {}).get(k, 0) for k in USAGE_KEYS]])
    audit(db, "admin.users_export", admin.id, None, None, days=days)
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="users-{days}d.csv"'})


def _csv_safe(v: str) -> str:
    """Stop spreadsheet apps from running a user-supplied name as a formula."""
    return "'" + v if v and v[0] in "=+-@\t\r" else v


@router.get("/users")
def users(q: str | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(User)
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%") | User.name.ilike(f"%{q}%"))
    per_user = _per_user(db, datetime.now(timezone.utc) - timedelta(days=30))
    orgs = {o.id: o.name for o in db.scalars(select(Organization))}
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "is_active": u.is_active, "org_id": u.org_id, "org_name": orgs.get(u.org_id),
             "preferred_language": u.preferred_language, "google_only": u.password_hash is None,
             "created_at": u.created_at.isoformat(), "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
             "usage_30d": {k: per_user.get(u.id, {}).get(k, 0) for k in USAGE_KEYS}}
            for u in db.scalars(stmt.order_by(User.created_at.desc()).limit(500))]


@router.patch("/users/{user_id}")
def update_user(user_id: str, body: UserUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if body.role:
        if body.role not in ROLES:
            raise HTTPException(400, f"role must be one of {ROLES}")
        u.role = body.role
    if body.is_active is not None:
        if u.id == admin.id and not body.is_active:
            raise HTTPException(400, "You cannot disable yourself")
        u.is_active = body.is_active
    db.commit()
    audit(db, "admin.user_update", admin.id, None, u.id, role=u.role, active=u.is_active)
    return {"id": u.id, "role": u.role, "is_active": u.is_active}


@router.get("/organizations")
def orgs(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(Organization, func.count(User.id)).outerjoin(User, User.org_id == Organization.id).group_by(Organization.id).order_by(Organization.created_at.desc())).all()
    return [{"id": o.id, "name": o.name, "org_type": o.org_type, "plan": o.plan, "monthly_quota": o.monthly_quota, "members": n, "created_at": o.created_at.isoformat()} for o, n in rows]


@router.patch("/organizations/{org_id}")
def update_org(org_id: str, body: OrgUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    o = db.get(Organization, org_id)
    if not o:
        raise HTTPException(404, "Organisation not found")
    if body.plan:
        o.plan = body.plan
    if body.monthly_quota is not None:
        o.monthly_quota = body.monthly_quota
    if body.org_type:
        if body.org_type not in ORG_TYPES:
            raise HTTPException(400, "bad org_type")
        o.org_type = body.org_type
    db.commit()
    audit(db, "admin.org_update", admin.id, o.id, o.id, plan=o.plan)
    return {"id": o.id, "plan": o.plan, "monthly_quota": o.monthly_quota, "org_type": o.org_type}


@router.get("/audit")
def audit_logs(action: str | None = None, limit: int = 200, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = select(AuditLog)
    if action:
        q = q.where(AuditLog.action.ilike(f"{action}%"))
    return [{"id": a.id, "action": a.action, "actor_id": a.actor_id, "org_id": a.org_id, "target": a.target, "meta": a.meta, "ip": a.ip, "created_at": a.created_at.isoformat()}
            for a in db.scalars(q.order_by(AuditLog.created_at.desc()).limit(min(limit, 1000)))]
