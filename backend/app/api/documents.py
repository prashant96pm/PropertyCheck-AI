import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.db import get_db
from app.models import Document, Property, User
from app.services import search as search_svc
from app.services.documents import classify, extract_fields, extract_text, process_document, serialize_document
from app.services.records import serialize_property

router = APIRouter(prefix="/documents", tags=["documents"])
ALLOWED = {"application/pdf", "image/png", "image/jpeg", "image/webp", "text/plain"}


@router.post("")
async def upload(file: UploadFile = File(...), property_id: str | None = Form(None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    mime = file.content_type or "application/octet-stream"
    if mime not in ALLOWED:
        raise HTTPException(415, f"Unsupported file type {mime}. Allowed: PDF, PNG, JPEG, WEBP, TXT")
    data = await file.read()
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {s.max_upload_mb} MB")
    if property_id and not db.get(Property, property_id):
        raise HTTPException(404, "Property not found")
    folder = s.storage_dir / "documents" / user.id
    folder.mkdir(parents=True, exist_ok=True)
    safe = Path(file.filename or "upload").name[:150]
    path = folder / f"{uuid.uuid4().hex}_{safe}"
    path.write_bytes(data)
    doc = Document(user_id=user.id, property_id=property_id, filename=safe, mime_type=mime, size_bytes=len(data), storage_path=str(path))
    db.add(doc)
    db.commit()
    doc = process_document(db, doc, data)
    return serialize_document(doc)


@router.post("/identify")
async def identify(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Read a photo or scan of an old property document and find the parcel it refers to.
    The file is processed in memory and not stored."""
    s = get_settings()
    mime = file.content_type or "application/octet-stream"
    if mime not in ALLOWED:
        raise HTTPException(415, f"Unsupported file type {mime}. Allowed: PDF, PNG, JPEG, WEBP, TXT")
    data = await file.read()
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {s.max_upload_mb} MB")
    text, method = extract_text(data, mime, file.filename or "upload")
    fields = extract_fields(text) if text.strip() else {}
    matches: list = []
    survey, village = fields.get("survey_no"), fields.get("village")
    if survey:
        items, _ = search_svc.search_properties(db, survey_no=survey, village=village, limit=10)
        if not items and village:
            items, _ = search_svc.search_properties(db, survey_no=survey, limit=10)
        matches = items
    if not matches:
        for party in ("owner", "purchaser", "vendor"):
            if fields.get(party):
                matches, _ = search_svc.search_properties(db, owner=fields[party], limit=10)
                if matches:
                    break
    return {"doc_type": classify(text) if text.strip() else "UNKNOWN", "method": method, "fields": fields,
            "matches": [serialize_property(p, brief=True) for p in matches], "readable": bool(text.strip())}


@router.get("")
def list_docs(property_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Document).where(Document.user_id == user.id)
    if property_id:
        q = q.where(Document.property_id == property_id)
    return [serialize_document(d) for d in db.scalars(q.order_by(Document.created_at.desc()).limit(200))]


def _own(db, doc_id, user) -> Document:
    d = db.get(Document, doc_id)
    if not d or d.user_id != user.id:
        raise HTTPException(404, "Document not found")
    return d


@router.get("/{doc_id}")
def get_doc(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return serialize_document(_own(db, doc_id, user), include_text=True)


@router.delete("/{doc_id}")
def delete_doc(doc_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = _own(db, doc_id, user)
    Path(d.storage_path).unlink(missing_ok=True)
    db.delete(d)
    db.commit()
    return {"ok": True}
