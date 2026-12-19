"""Official copies of land records (Landeed). Only POST /official-copies costs money, and only after
the user confirms the price it was shown."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_admin
from app.db import get_db
from app.core.config import get_settings
from app.models import Document, OfficialCopy, Property, User
from app.services import official_copies as oc
from app.services.audit import audit

router = APIRouter(tags=["official-copies"])


class OrderIn(BaseModel):
    property_id: str
    product: str = Field(max_length=80)
    address_id: int | None = None
    address_display: str | None = Field(None, max_length=300)
    fields: dict[str, str | int | None] = Field(default_factory=dict)
    confirm_price_paise: int  # the price the user saw and accepted


def _prop(db: Session, property_id: str) -> Property:
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(404, "Property not found")
    return prop


def _err(e: oc.CopyError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


def _own(db: Session, user: User, copy_id: str) -> OfficialCopy:
    o = db.get(OfficialCopy, copy_id)
    if not o or (o.user_id != user.id and user.role != "admin"):
        raise HTTPException(404, "Not found")
    return o


@router.get("/properties/{property_id}/official-copies/options")
def options(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return oc.options_for(_prop(db, property_id))


@router.get("/properties/{property_id}/official-copies/addresses")
def addresses(property_id: str, product: str, q: str = Query(min_length=1, max_length=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return oc.search_addresses(_prop(db, property_id), product, q)
    except oc.CopyError as e:
        raise _err(e) from e


@router.get("/properties/{property_id}/official-copies/pick-list")
def pick_list(property_id: str, product: str, list: str, address_id: int | None = None, q: str | None = Query(None, max_length=200),
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return oc.list_options(_prop(db, property_id), product, list, address_id, q)
    except oc.CopyError as e:
        raise _err(e) from e


@router.get("/properties/{property_id}/official-copies")
def list_for_property(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(OfficialCopy).where(OfficialCopy.property_id == property_id)
    if user.role != "admin":
        q = q.where(OfficialCopy.user_id == user.id)
    return [oc.serialize(o) for o in db.scalars(q.order_by(OfficialCopy.created_at.desc()).limit(100))]


@router.post("/official-copies")
def order(body: OrderIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = _prop(db, body.property_id)
    try:
        o = oc.place_order(db, user, prop, body.product, body.address_id, body.address_display, body.fields, body.confirm_price_paise)
    except oc.CopyError as e:
        raise _err(e) from e
    audit(db, "official_copy.order", user.id, user.org_id, prop.id, product=body.product, price_paise=o.price_paise, is_mock=o.is_mock, copy_id=o.id)
    return oc.serialize(o)


@router.post("/official-copies/{copy_id}/refresh")
def refresh(copy_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Free: reads the request again (never starts a new search)."""
    return oc.serialize(oc.refresh(db, _own(db, user, copy_id)))


@router.get("/official-copies/{copy_id}/file")
def file(copy_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    o = _own(db, user, copy_id)
    doc = db.get(Document, o.document_id) if o.document_id else None
    if not doc:
        raise HTTPException(404, "The copy has not been stored yet")
    path = Path(doc.storage_path).resolve()
    if not path.is_relative_to(get_settings().storage_dir.resolve()) or not path.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(path, media_type=doc.mime_type, filename=doc.filename, content_disposition_type="inline")


@router.get("/admin/official-copies")
def admin_summary(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return oc.admin_summary(db)


@router.get("/places/search")
def search_places(state: str = Query(min_length=2, max_length=2), q: str = Query(max_length=200), user: User = Depends(get_current_user)):
    """Find a village in the state's official list (free lookup, no document is ordered)."""
    try:
        return oc.find_places(state.upper(), q)
    except oc.CopyError as e:
        raise _err(e) from e


@router.get("/places/survey-numbers")
def place_survey_numbers(state: str = Query(min_length=2, max_length=2), address_id: int = Query(gt=0), q: str | None = Query(None, max_length=50),
                         user: User = Depends(get_current_user)):
    """Survey numbers recorded for a village, where the state's list has them (free lookup)."""
    try:
        return oc.survey_numbers(state.upper(), address_id, q)
    except oc.CopyError as e:
        raise _err(e) from e
