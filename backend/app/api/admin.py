from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import llm
from app.connectors.registry import connectors
from app.core.deps import require_admin
from app.db import get_db
from app.models import ORG_TYPES, ROLES, ApiUsage, AuditLog, BulkJob, Conversation, Document, Organization, Property, Report, RiskAssessment, User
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


@router.get("/users")
def users(q: str | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(User)
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%") | User.name.ilike(f"%{q}%"))
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "is_active": u.is_active, "org_id": u.org_id,
             "created_at": u.created_at.isoformat(), "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}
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
