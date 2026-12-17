from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db import get_db
from app.models import Property, Report, User
from app.services import reports as rsvc
from app.services.audit import audit

router = APIRouter(tags=["reports"])


@router.post("/properties/{property_id}/reports")
def create_report(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(404, "Property not found")
    r = rsvc.generate_report(db, prop, user.id)
    audit(db, "report.generate", user.id, user.org_id, r.id, property_id=prop.id)
    return rsvc.serialize_report(r)


@router.get("/reports")
def list_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [rsvc.serialize_report(r) for r in db.scalars(select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()).limit(200))]


def _own(db, report_id, user) -> Report:
    r = db.get(Report, report_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Report not found")
    return r


@router.get("/reports/{report_id}")
def get_report(report_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = _own(db, report_id, user)
    return {**rsvc.serialize_report(r), "snapshot": r.snapshot}


@router.get("/reports/{report_id}/pdf")
def report_pdf(report_id: str, lang: str | None = Query(None, description="Report language (en, hi, kn, ...). Defaults to the user's language."),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = _own(db, report_id, user)
    path = rsvc.ensure_pdf(r, lang or user.preferred_language)
    return FileResponse(path, media_type="application/pdf", filename=f"PropertyCheck-{r.property_id}-{r.id}{_suffix(path)}.pdf")


def _suffix(path: Path) -> str:
    """'-hi' for a Hindi file, '' for English."""
    parts = path.stem.split(".")
    return f"-{parts[-1]}" if len(parts) > 1 else ""


@router.post("/reports/{report_id}/share")
def share_report(report_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = _own(db, report_id, user)
    return {"share_token": rsvc.share(db, r)}


@router.delete("/reports/{report_id}/share")
def unshare_report(report_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = _own(db, report_id, user)
    r.share_token = None
    db.commit()
    return {"ok": True}


@router.get("/shared/{token}")
def shared(token: str, db: Session = Depends(get_db)):
    r = db.scalar(select(Report).where(Report.share_token == token))
    if not r:
        raise HTTPException(404, "Link expired or invalid")
    return {**rsvc.serialize_report(r), "snapshot": r.snapshot}


@router.get("/shared/{token}/pdf")
def shared_pdf(token: str, lang: str | None = Query(None, description="Report language (en, hi, kn, ...). Defaults to English."), db: Session = Depends(get_db)):
    r = db.scalar(select(Report).where(Report.share_token == token))
    if not r:
        raise HTTPException(404, "Link expired or invalid")
    path = rsvc.ensure_pdf(r, lang)
    return FileResponse(path, media_type="application/pdf", filename=f"PropertyCheck-{r.property_id}{_suffix(path)}.pdf")
