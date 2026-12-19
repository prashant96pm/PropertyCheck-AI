"""A person's own data: download a copy, or delete the account. These back the rights described in the
privacy policy (access and erasure under India's Digital Personal Data Protection Act, 2023)."""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.db import get_db
from app.models import AuditLog, Conversation, Document, MemoryFact, Notification, Report, User, Watch
from app.services.audit import audit

router = APIRouter(prefix="/account", tags=["account"])
log = logging.getLogger("propertycheck")


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


@router.get("/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything stored about the signed-in person, as one JSON file."""
    org = user.organization
    convs = db.scalars(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.created_at)).all()
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "profile": {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "preferred_language": user.preferred_language,
                    "signed_in_with": "password" if user.password_hash else "google",
                    "created_at": _iso(user.created_at), "last_login_at": _iso(user.last_login_at)},
        "organization": {"id": org.id, "name": org.name, "type": org.org_type} if org else None,
        "documents": [{"id": d.id, "filename": d.filename, "type": d.doc_type, "uploaded_at": _iso(d.created_at), "property_id": d.property_id,
                       "extracted_fields": d.extracted_fields, "extracted_text": d.extracted_text, "summary": d.ai_summary}
                      for d in db.scalars(select(Document).where(Document.user_id == user.id))],
        "reports": [{"id": r.id, "property_id": r.property_id, "created_at": _iso(r.created_at), "shared": bool(r.share_token)}
                    for r in db.scalars(select(Report).where(Report.user_id == user.id))],
        "conversations": [{"id": c.id, "title": c.title, "property_id": c.property_id, "created_at": _iso(c.created_at),
                           "messages": [{"role": m.role, "content": m.content, "at": _iso(m.created_at)} for m in c.messages]} for c in convs],
        "assistant_memory": [{"fact": m.fact, "property_id": m.property_id, "created_at": _iso(m.created_at)}
                             for m in db.scalars(select(MemoryFact).where(MemoryFact.user_id == user.id))],
        "watchlist": [{"property_id": w.property_id} for w in db.scalars(select(Watch).where(Watch.user_id == user.id))],
        "notifications": [{"title": n.title, "body": n.body, "read": n.read, "created_at": _iso(n.created_at)}
                          for n in db.scalars(select(Notification).where(Notification.user_id == user.id))],
        "activity_log": [{"action": a.action, "target": a.target, "ip": a.ip, "at": _iso(a.created_at)}
                         for a in db.scalars(select(AuditLog).where(AuditLog.actor_id == user.id).order_by(AuditLog.created_at.desc()).limit(1000))],
    }
    audit(db, "account.export", user.id, user.org_id, user.id)
    name = f"propertycheck-my-data-{datetime.now(timezone.utc):%Y%m%d}.json"
    return Response(json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


class DeleteIn(BaseModel):
    # The account password, or the account email for people who sign in with Google only.
    confirm: str = Field(min_length=1, max_length=320)


def _remove_file(path: str | None) -> None:
    if not path:
        return
    try:
        p = Path(path)
        root = get_settings().storage_dir.resolve()
        if p.resolve().is_relative_to(root):  # never delete outside the storage folder
            p.unlink(missing_ok=True)
    except OSError:
        log.warning("Could not delete stored file %s", path)


@router.delete("")
def delete_my_account(body: DeleteIn, response: Response, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete the account and the personal data tied to it. Records fetched from land-record sources stay,
    because they are not the person's data and other users rely on them; they lose the link to this person."""
    from app.seed import is_demo_account

    if is_demo_account(user.email):
        raise HTTPException(403, {"code": "demo_account", "message": "Demo accounts are shared and can't be deleted"})
    ok = verify_password(body.confirm, user.password_hash) if user.password_hash else body.confirm.strip().lower() == user.email.lower()
    if not ok:
        raise HTTPException(403, {"code": "confirm_failed", "message": "Confirmation did not match"})
    if user.role == "admin" and db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.id != user.id, User.is_active)) == 0:
        raise HTTPException(409, {"code": "last_platform_admin", "message": "Make someone else a platform admin first"})
    if user.role == "org_admin" and user.org_id:
        others = db.scalar(select(func.count()).select_from(User).where(User.org_id == user.org_id, User.id != user.id))
        admins = db.scalar(select(func.count()).select_from(User).where(User.org_id == user.org_id, User.id != user.id, User.role == "org_admin"))
        if others and not admins:
            raise HTTPException(409, {"code": "last_org_admin", "message": "Make another member an organisation admin first"})

    for d in db.scalars(select(Document).where(Document.user_id == user.id)):
        _remove_file(d.storage_path)
    reports = db.scalars(select(Report).where(Report.user_id == user.id)).all()
    for r in reports:
        _remove_file(r.pdf_path)
    db.execute(delete(Report).where(Report.user_id == user.id))
    # Security log entries stay (they record actions, not profile data) but lose the IP address.
    db.execute(AuditLog.__table__.update().where(AuditLog.actor_id == user.id).values(ip=None))
    uid, org_id = user.id, user.org_id
    db.delete(user)  # documents, conversations, memory, watchlist and notifications cascade
    db.commit()
    # The audit entry keeps only the internal id, not the name or email.
    audit(db, "account.deleted", None, org_id, uid, request.client.host if request.client else None, reports=len(reports))
    response.delete_cookie(get_settings().cookie_name, path="/")
    return {"ok": True}
