"""B2B: organisation workspace for banks, NBFCs, legal firms, government and developers."""
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, EmailStr, Field, HttpUrl
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.deps import require_org_admin, require_org_user
from app.core.security import generate_api_key, hash_password
from app.db import get_db
from app.models import ApiKey, ApiUsage, BulkJob, CaseFile, Organization, Property, RiskAssessment, User, Verification, Webhook
from app.services import analysis, bulk
from app.services import records as rs
from app.services.audit import audit
from app.services.webhooks import UnsafeWebhookUrl, validate_webhook_url

router = APIRouter(prefix="/org", tags=["organisation"])
API_SCOPES = ("records:read", "risk:read", "verify:write", "bulk:write", "reports:write")
CASE_KINDS = {"bank": "loan", "nbfc": "loan", "legal": "legal_opinion", "government": "gov_review", "developer": "acquisition", "enterprise": "acquisition"}


class MemberIn(BaseModel):
    name: str
    email: EmailStr
    role: str = "analyst"


class CaseIn(BaseModel):
    property_id: str
    applicant_name: str
    reference: str | None = None
    amount_inr: int | None = None
    notes: str | None = None
    kind: str | None = None


class CaseUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None


class KeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    environment: str = "sandbox"
    scopes: list[str] = list(API_SCOPES)


class WebhookIn(BaseModel):
    url: HttpUrl
    events: list[str] = ["bulk_job.completed", "verification.completed", "watch.changed"]


@router.get("")
def org_info(user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    org = db.get(Organization, user.org_id)
    members = db.scalars(select(User).where(User.org_id == org.id).order_by(User.created_at))
    return {"id": org.id, "name": org.name, "org_type": org.org_type, "plan": org.plan, "monthly_quota": org.monthly_quota,
            "members": [{"id": m.id, "name": m.name, "email": m.email, "role": m.role} for m in members]}


@router.post("/members")
def add_member(body: MemberIn, user: User = Depends(require_org_admin), db: Session = Depends(get_db)):
    if body.role not in ("analyst", "org_admin"):
        raise HTTPException(400, "role must be analyst or org_admin")
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "User already exists")
    temp = secrets.token_urlsafe(10)
    m = User(name=body.name, email=body.email.lower(), role=body.role, org_id=user.org_id, password_hash=hash_password(temp))
    db.add(m)
    db.commit()
    audit(db, "org.member_add", user.id, user.org_id, m.id)
    return {"id": m.id, "email": m.email, "temporary_password": temp}


# ---- Dashboard --------------------------------------------------------------
@router.get("/dashboard")
def dashboard(user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    org = db.get(Organization, user.org_id)
    cases = list(db.scalars(select(CaseFile).where(CaseFile.org_id == org.id)))
    by_status, by_grade = {}, {}
    exposure = 0
    for c in cases:
        by_status[c.status] = by_status.get(c.status, 0) + 1
        by_grade[c.risk_grade or "UNSCORED"] = by_grade.get(c.risk_grade or "UNSCORED", 0) + 1
        if c.amount_inr and c.risk_grade in ("HIGH", "CRITICAL"):
            exposure += c.amount_inr
    since = datetime.now(timezone.utc) - timedelta(days=30)
    verifs = db.scalar(select(func.count(Verification.id)).where(Verification.org_id == org.id, Verification.created_at >= since)) or 0
    api_calls = db.scalar(select(func.count(ApiUsage.id)).where(ApiUsage.org_id == org.id, ApiUsage.created_at >= since)) or 0
    daily = db.execute(select(func.date_trunc("day", ApiUsage.created_at).label("d"), func.count()).where(ApiUsage.org_id == org.id, ApiUsage.created_at >= since)
                       .group_by("d").order_by("d")).all()
    state_rows = db.execute(select(Property.state, func.count()).join(CaseFile, CaseFile.property_id == Property.id).where(CaseFile.org_id == org.id).group_by(Property.state)).all()
    jobs = db.scalars(select(BulkJob).where(BulkJob.org_id == org.id).order_by(BulkJob.created_at.desc()).limit(5))
    return {
        "org": {"name": org.name, "org_type": org.org_type, "plan": org.plan},
        "case_kind": CASE_KINDS.get(org.org_type, "acquisition"),
        "totals": {"cases": len(cases), "verifications_30d": verifs, "api_calls_30d": api_calls, "high_risk_exposure_inr": exposure,
                   "open_cases": sum(1 for c in cases if c.status in ("open", "under_review"))},
        "by_status": by_status, "by_grade": by_grade,
        "by_state": [{"state": s, "count": n} for s, n in state_rows],
        "api_daily": [{"date": d.date().isoformat(), "count": n} for d, n in daily],
        "recent_jobs": [{"id": j.id, "status": j.status, "total": j.total, "processed": j.processed, "failed": j.failed, "created_at": j.created_at.isoformat()} for j in jobs],
    }


# ---- Case files (loan applications / legal matters / reviews) -------------
def ser_case(c: CaseFile, p: Property | None = None) -> dict:
    return {"id": c.id, "kind": c.kind, "reference": c.reference, "applicant_name": c.applicant_name, "amount_inr": c.amount_inr, "status": c.status,
            "risk_grade": c.risk_grade, "notes": c.notes, "property_id": c.property_id, "created_at": c.created_at.isoformat(), "updated_at": c.updated_at.isoformat(),
            "property": rs.serialize_property(p, brief=True) if p else None}


@router.get("/cases")
def list_cases(status: str | None = None, user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    q = select(CaseFile, Property).join(Property, Property.id == CaseFile.property_id).where(CaseFile.org_id == user.org_id)
    if status:
        q = q.where(CaseFile.status == status)
    return [ser_case(c, p) for c, p in db.execute(q.order_by(CaseFile.updated_at.desc()).limit(500)).all()]


@router.post("/cases")
def create_case(body: CaseIn, user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    prop = db.get(Property, body.property_id)
    if not prop:
        raise HTTPException(404, "Property not found")
    org = db.get(Organization, user.org_id)
    ra = analysis.latest_assessment(db, prop.id) or analysis.run_assessment(db, prop, user.id, use_ai=False)
    n = (db.scalar(select(func.count(CaseFile.id)).where(CaseFile.org_id == org.id)) or 0) + 1
    c = CaseFile(org_id=org.id, property_id=prop.id, kind=body.kind or CASE_KINDS.get(org.org_type, "acquisition"),
                 reference=body.reference or f"{org.org_type[:3].upper()}-{datetime.now().year}-{n:05d}", applicant_name=body.applicant_name,
                 amount_inr=body.amount_inr, notes=body.notes, risk_grade=ra.grade, status="under_review", assigned_to=user.id)
    db.add(c)
    db.commit()
    audit(db, "case.create", user.id, user.org_id, c.id)
    return ser_case(c, prop)


@router.patch("/cases/{case_id}")
def update_case(case_id: str, body: CaseUpdate, user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    c = db.get(CaseFile, case_id)
    if not c or c.org_id != user.org_id:
        raise HTTPException(404, "Case not found")
    allowed = {"open", "under_review", "approved", "rejected", "on_hold", "closed", "disbursed"}
    if body.status:
        if body.status not in allowed:
            raise HTTPException(400, f"status must be one of {sorted(allowed)}")
        c.status = body.status
    if body.notes is not None:
        c.notes = body.notes
    c.updated_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, "case.update", user.id, user.org_id, c.id, status=c.status)
    return ser_case(c, db.get(Property, c.property_id))


# ---- API keys & webhooks ----------------------------------------------------
@router.get("/api-keys")
def list_keys(user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    return [{"id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "environment": k.environment, "created_at": k.created_at.isoformat(),
             "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None, "revoked": k.revoked_at is not None}
            for k in db.scalars(select(ApiKey).where(ApiKey.org_id == user.org_id).order_by(ApiKey.created_at.desc()))]


@router.post("/api-keys")
def create_key(body: KeyIn, user: User = Depends(require_org_admin), db: Session = Depends(get_db)):
    bad = set(body.scopes) - set(API_SCOPES)
    if bad:
        raise HTTPException(400, f"Unknown scopes: {sorted(bad)}")
    raw, prefix, h = generate_api_key(body.environment)
    k = ApiKey(org_id=user.org_id, name=body.name, prefix=prefix, key_hash=h, scopes=body.scopes, environment=body.environment, created_by=user.id)
    db.add(k)
    db.commit()
    audit(db, "api_key.create", user.id, user.org_id, k.id)
    return {"id": k.id, "key": raw, "prefix": prefix, "note": "Store this key now. It will not be shown again."}


@router.delete("/api-keys/{key_id}")
def revoke_key(key_id: str, user: User = Depends(require_org_admin), db: Session = Depends(get_db)):
    k = db.get(ApiKey, key_id)
    if not k or k.org_id != user.org_id:
        raise HTTPException(404, "Key not found")
    k.revoked_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, "api_key.revoke", user.id, user.org_id, k.id)
    return {"ok": True}


@router.get("/webhooks")
def list_webhooks(user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    return [{"id": h.id, "url": h.url, "events": h.events, "active": h.active, "last_status": h.last_status} for h in db.scalars(select(Webhook).where(Webhook.org_id == user.org_id))]


@router.post("/webhooks")
def create_webhook(body: WebhookIn, user: User = Depends(require_org_admin), db: Session = Depends(get_db)):
    try:
        validate_webhook_url(str(body.url))
    except UnsafeWebhookUrl as e:
        raise HTTPException(400, str(e))
    h = Webhook(org_id=user.org_id, url=str(body.url), events=body.events, secret=secrets.token_hex(24))
    db.add(h)
    db.commit()
    return {"id": h.id, "url": h.url, "events": h.events, "secret": h.secret}


@router.delete("/webhooks/{hook_id}")
def delete_webhook(hook_id: str, user: User = Depends(require_org_admin), db: Session = Depends(get_db)):
    h = db.get(Webhook, hook_id)
    if not h or h.org_id != user.org_id:
        raise HTTPException(404, "Not found")
    db.delete(h)
    db.commit()
    return {"ok": True}


# ---- Bulk verification ------------------------------------------------------
def ser_job(j: BulkJob, results=False) -> dict:
    out = {"id": j.id, "status": j.status, "total": j.total, "processed": j.processed, "failed": j.failed, "created_at": j.created_at.isoformat(),
           "finished_at": j.finished_at.isoformat() if j.finished_at else None}
    if results:
        out["results"] = j.results
    return out


@router.post("/bulk")
async def bulk_upload(background: BackgroundTasks, file: UploadFile = File(...), user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    try:
        rows = bulk.parse_csv(await file.read())
    except (ValueError, UnicodeDecodeError) as e:
        raise HTTPException(400, str(e))
    if not rows:
        raise HTTPException(400, "CSV has no rows")
    job = BulkJob(org_id=user.org_id, user_id=user.id, rows=rows, total=len(rows))
    db.add(job)
    db.commit()
    background.add_task(bulk.run_job, job.id)
    audit(db, "bulk.create", user.id, user.org_id, job.id, rows=len(rows))
    return ser_job(job)


@router.get("/bulk")
def list_jobs(user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    return [ser_job(j) for j in db.scalars(select(BulkJob).where(BulkJob.org_id == user.org_id).order_by(BulkJob.created_at.desc()).limit(50))]


@router.get("/bulk/{job_id}")
def get_job(job_id: str, user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    j = db.get(BulkJob, job_id)
    if not j or j.org_id != user.org_id:
        raise HTTPException(404, "Job not found")
    return ser_job(j, results=True)


@router.get("/bulk/{job_id}/results.csv", response_class=PlainTextResponse)
def job_csv(job_id: str, user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    j = db.get(BulkJob, job_id)
    if not j or j.org_id != user.org_id:
        raise HTTPException(404, "Job not found")
    return PlainTextResponse(bulk.results_csv(j), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={j.id}.csv"})


@router.get("/government/insights")
def gov_insights(user: User = Depends(require_org_user), db: Session = Depends(get_db)):
    """Aggregate view for government users: data-quality and dispute signals by district (across indexed parcels)."""
    org = db.get(Organization, user.org_id)
    if org.org_type not in ("government",) and user.role != "admin":
        raise HTTPException(403, "Government organisations only")
    latest = select(RiskAssessment.property_id, func.max(RiskAssessment.created_at).label("m")).group_by(RiskAssessment.property_id).subquery()
    rows = db.execute(
        select(Property.state, Property.district, func.count(Property.id), func.avg(RiskAssessment.score),
               func.sum(case((RiskAssessment.grade.in_(["HIGH", "CRITICAL"]), 1), else_=0)))
        .join(latest, latest.c.property_id == Property.id).join(RiskAssessment, (RiskAssessment.property_id == latest.c.property_id) & (RiskAssessment.created_at == latest.c.m))
        .group_by(Property.state, Property.district).order_by(func.avg(RiskAssessment.score).desc())
    ).all()
    return [{"state": s, "district": d, "parcels_assessed": n, "avg_risk": round(float(a or 0), 1), "high_risk": int(h or 0)} for s, d, n, a, h in rows]
