from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import ConnectorError, NoLiveSourceError
from app.connectors.states import STATES
from app.core.deps import get_current_user
from app.db import get_db
from app.models import Property, RiskAssessment, User, Verification, Watch
from app.services import analysis, search
from app.services import records as rs
from app.services.audit import audit

router = APIRouter(prefix="/properties", tags=["properties"])


class RetrieveIn(BaseModel):
    state: str
    district: str = Field(min_length=2)
    village: str = Field(min_length=2)
    survey_no: str = Field(min_length=1, max_length=40)
    taluk: str | None = None
    khata_no: str | None = None
    force_refresh: bool = False


class VerifyIn(BaseModel):
    claimed_owner: str = Field(min_length=2)


def get_property_or_404(db: Session, property_id: str) -> Property:
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(404, "Property not found")
    return prop


@router.post("/retrieve")
def retrieve(body: RetrieveIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Look up a parcel by revenue coordinates; fetches records from the state's connector if not cached."""
    try:
        q = rs.normalise_query(body.state, body.district, body.village, body.survey_no, body.taluk, body.khata_no)
        prop = rs.retrieve_property(db, q, user.id, body.force_refresh)
    except rs.RetrievalError as e:
        raise HTTPException(400, str(e))
    except NoLiveSourceError as e:
        raise HTTPException(422, str(e))
    except (ConnectorError, LookupError) as e:
        raise HTTPException(502, f"Record source unavailable: {e}")
    audit(db, "property.retrieve", user.id, user.org_id, prop.id, request.client.host if request.client else None, survey_no=prop.survey_no, state=prop.state_code)
    return {"property": rs.serialize_property(prop), "records": [rs.serialize_record(r) for r in rs.get_records(db, prop)]}


@router.get("/search")
def search_props(q: str | None = None, state: str | None = None, district: str | None = None, village: str | None = None,
                 survey_no: str | None = None, owner: str | None = None, khata_no: str | None = None, ulpin: str | None = None,
                 lat: float | None = None, lng: float | None = None, radius_m: float | None = Query(None, le=50000),
                 bbox: str | None = Query(None, description="minLng,minLat,maxLng,maxLat"), limit: int = Query(25, le=100), offset: int = 0,
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    bb = None
    if bbox:
        try:
            bb = tuple(float(x) for x in bbox.split(","))
            assert len(bb) == 4
        except (ValueError, AssertionError):
            raise HTTPException(400, "bbox must be minLng,minLat,maxLng,maxLat")
    rows, total = search.search_properties(db, q=q, state=state, district=district, village=village, survey_no=survey_no, owner=owner,
                                           khata_no=khata_no, ulpin=ulpin, lat=lat, lng=lng, radius_m=radius_m, bbox=bb, limit=limit, offset=offset)
    latest = {}
    if rows:
        for ra in db.scalars(select(RiskAssessment).where(RiskAssessment.property_id.in_([p.id for p in rows])).order_by(RiskAssessment.created_at)):
            latest[ra.property_id] = ra
    return {"total": total, "items": [{**rs.serialize_property(p, brief=True), "risk": {"score": latest[p.id].score, "grade": latest[p.id].grade} if p.id in latest else None} for p in rows]}


@router.get("/map")
def map_features(bbox: str, limit: int = Query(300, le=1000), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        bb = tuple(float(x) for x in bbox.split(","))
    except ValueError:
        raise HTTPException(400, "bad bbox")
    rows, _ = search.search_properties(db, bbox=bb, limit=limit)
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": rs.property_geojson(p), "properties": {"id": p.id, "survey_no": p.survey_no, "village": p.village, "owner": p.current_owner, "is_mock": p.is_mock}}
        for p in rows if p.geom is not None]}


@router.get("/{property_id}")
def get_property(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    ra = analysis.latest_assessment(db, prop.id)
    watching = db.scalar(select(Watch).where(Watch.user_id == user.id, Watch.property_id == prop.id, Watch.active.is_(True))) is not None
    st = STATES[prop.state_code]
    return {"property": rs.serialize_property(prop), "state_info": {"ror_name": st.ror_name, "urban_record": st.urban_record, "revenue_portal": st.revenue_portal,
                                                                   "registration_portal": st.registration_portal, "languages": list(st.languages)},
            "assessment": analysis.serialize_assessment(ra) if ra else None, "watching": watching}


@router.get("/{property_id}/records")
def get_records(property_id: str, types: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    return {"records": [rs.serialize_record(r) for r in rs.get_records(db, prop, types.split(",") if types else None)]}


@router.post("/{property_id}/refresh")
def refresh(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        prop = rs.refresh_property(db, get_property_or_404(db, property_id), user.id)
    except NoLiveSourceError as e:
        raise HTTPException(422, str(e))
    except ConnectorError as e:
        raise HTTPException(502, f"Record source unavailable: {e}")
    return {"property": rs.serialize_property(prop)}


@router.get("/{property_id}/title-chain")
def title_chain(property_id: str, years: int = Query(30, ge=1, le=100), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    ror = next(iter(rs.get_records(db, prop, ["ROR"])), None)
    chain = analysis.analyse_title_chain(rs.get_transfers(db, prop), (ror.data or {}).get("owner") if ror else prop.current_owner, years)
    return {**chain, "is_mock": prop.is_mock}


@router.get("/{property_id}/encumbrances")
def encumbrances(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    return {"is_mock": prop.is_mock, "items": [rs.serialize_encumbrance(e) for e in rs.get_encumbrances(db, prop)]}


@router.get("/{property_id}/litigation")
def litigation(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    return {"is_mock": prop.is_mock, "items": [rs.serialize_litigation(c) for c in rs.get_litigation(db, prop)]}


@router.post("/{property_id}/assess")
def assess(property_id: str, use_ai: bool = True, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    ra = analysis.run_assessment(db, prop, user.id, use_ai)
    audit(db, "property.assess", user.id, user.org_id, prop.id, score=ra.score)
    return analysis.serialize_assessment(ra)


@router.get("/{property_id}/assessment")
def latest(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ra = analysis.latest_assessment(db, get_property_or_404(db, property_id).id)
    if not ra:
        raise HTTPException(404, "No assessment yet")
    return analysis.serialize_assessment(ra)


@router.post("/{property_id}/verify-owner")
def verify_owner(property_id: str, body: VerifyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    v = analysis.verify_ownership(db, prop, body.claimed_owner, user.id, user.org_id)
    return {"id": v.id, "result": v.result, "match_score": v.match_score, **v.details}


@router.get("/{property_id}/verifications")
def verifications(property_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Verification).where(Verification.property_id == property_id, Verification.user_id == user.id).order_by(Verification.created_at.desc()).limit(20))
    return [{"id": v.id, "claimed_owner": v.claimed_owner, "result": v.result, "match_score": v.match_score, "created_at": v.created_at.isoformat()} for v in rows]


@router.get("/{property_id}/nearby")
def nearby(property_id: str, radius_m: float = Query(3000, le=20000), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prop = get_property_or_404(db, property_id)
    return [{**rs.serialize_property(p, brief=True), "distance_m": round(d)} for p, d in search.nearby(db, prop, radius_m)]
