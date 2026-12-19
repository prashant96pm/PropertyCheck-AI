"""Record retrieval: query a connector, persist the normalised bundle, serialise for the API."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from geoalchemy2.shape import to_shape
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.connectors.base import ParcelBundle, ParcelQuery
from app.connectors.registry import connector_for
from app.connectors.states import STATES, expand_record_type, resolve_state
from app.models import Encumbrance, LandRecord, LitigationCase, OwnershipTransfer, Property


class RetrievalError(Exception):
    pass


def normalise_query(state: str, district: str, village: str, survey_no: str, taluk: str | None = None, khata_no: str | None = None) -> ParcelQuery:
    st = resolve_state(state)
    if not st:
        raise RetrievalError(f"Unsupported state '{state}'")
    if not (district and village and survey_no):
        raise RetrievalError("district, village and survey_no are required")
    return ParcelQuery(st.code, district.strip(), village.strip().title(), survey_no.strip().upper(), taluk.strip() if taluk else None, khata_no)


def find_property(db: Session, q: ParcelQuery) -> Property | None:
    return db.scalar(
        select(Property).where(
            Property.state_code == q.state_code,
            Property.district.ilike(q.district),
            Property.village.ilike(q.village),
            Property.survey_no == q.survey_no,
        )
    )


def _polygon_wkt(ring) -> str | None:
    if not ring:
        return None
    return "SRID=4326;POLYGON((" + ", ".join(f"{x} {y}" for x, y in ring) + "))"


def _apply_bundle(db: Session, prop: Property, b: ParcelBundle, user_id: str | None) -> None:
    prop.taluk = b.taluk
    prop.khata_no = b.khata_no
    prop.ulpin = b.ulpin
    prop.address = b.address
    prop.pincode = b.pincode
    prop.land_use = b.land_use
    prop.area_sqm = b.area_sqm
    prop.current_owner = b.current_owner
    prop.data_source = b.source
    prop.is_mock = b.is_mock
    prop.datasets_checked = sorted(b.datasets_checked)
    prop.last_refreshed_at = datetime.now(timezone.utc)
    wkt = _polygon_wkt(b.polygon)
    prop.geom = wkt
    if b.polygon:
        xs = [p[0] for p in b.polygon[:-1]]
        ys = [p[1] for p in b.polygon[:-1]]
        prop.centroid = f"SRID=4326;POINT({sum(xs) / len(xs)} {sum(ys) / len(ys)})"

    for model in (LandRecord, OwnershipTransfer, Encumbrance, LitigationCase):
        db.execute(delete(model).where(model.property_id == prop.id))
    db.flush()
    deed_record_id = None
    for r in b.records:
        rec = LandRecord(property_id=prop.id, record_type=r.record_type, local_name=r.local_name, status=r.status, source=b.source,
                         source_office=r.source_office, source_reference=r.source_reference, period_from=r.period_from, period_to=r.period_to,
                         data=r.data, is_mock=b.is_mock, requested_by=user_id)
        db.add(rec)
        db.flush()
        if r.record_type == "EC":
            deed_record_id = rec.id
    for t in b.transfers:
        db.add(OwnershipTransfer(property_id=prop.id, seq=t.seq, transfer_date=t.transfer_date, transfer_type=t.transfer_type, from_party=t.from_party,
                                 to_party=t.to_party, deed_no=t.deed_no, registration_office=t.registration_office, consideration_inr=t.consideration_inr,
                                 guideline_value_inr=t.guideline_value_inr, area_sqm=t.area_sqm, mutated=t.mutated, source_record_id=deed_record_id, is_mock=b.is_mock))
    for e in b.encumbrances:
        db.add(Encumbrance(property_id=prop.id, kind=e.kind, holder=e.holder, amount_inr=e.amount_inr, created_on=e.created_on, released_on=e.released_on,
                           deed_no=e.deed_no, status=e.status, is_mock=b.is_mock))
    for lc in b.litigation:
        db.add(LitigationCase(property_id=prop.id, court=lc.court, case_no=lc.case_no, case_type=lc.case_type, parties=lc.parties, status=lc.status,
                              filed_on=lc.filed_on, next_hearing=lc.next_hearing, is_mock=b.is_mock))


def retrieve_property(db: Session, q: ParcelQuery, user_id: str | None = None, force_refresh: bool = False) -> Property:
    """Return the property for these revenue coordinates, fetching from the connector if needed."""
    prop = find_property(db, q)
    if prop and not force_refresh and prop.last_refreshed_at:
        return prop
    connector = connector_for(q.state_code)
    bundle = connector.fetch_parcel(q)
    if not prop:
        state = STATES[q.state_code]
        prop = Property(state_code=q.state_code, state=state.name, district=q.district, village=q.village, survey_no=q.survey_no, created_by=user_id)
        db.add(prop)
        try:
            db.flush()
        except IntegrityError:  # another request created it concurrently
            db.rollback()
            existing = find_property(db, q)
            if existing:
                return existing
            raise
    _apply_bundle(db, prop, bundle, user_id)
    from app.services.copy_facts import apply_to_property

    apply_to_property(db, prop)  # official copies outrank the connector's data for the kinds they cover
    db.commit()
    db.refresh(prop)
    return prop


def refresh_property(db: Session, prop: Property, user_id: str | None = None) -> Property:
    q = ParcelQuery(prop.state_code, prop.district, prop.village, prop.survey_no, prop.taluk, prop.khata_no)
    return retrieve_property(db, q, user_id, force_refresh=True)


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------
def property_geojson(prop: Property) -> dict | None:
    if prop.geom is None:
        return None
    shape = to_shape(prop.geom)
    return {"type": "Polygon", "coordinates": [[list(c) for c in shape.exterior.coords]]}


def property_centroid(prop: Property) -> list[float] | None:
    if prop.centroid is None:
        return None
    p = to_shape(prop.centroid)
    return [p.x, p.y]


def serialize_property(prop: Property, brief: bool = False) -> dict:
    out = {
        "id": prop.id, "ulpin": prop.ulpin, "state_code": prop.state_code, "state": prop.state, "district": prop.district, "taluk": prop.taluk,
        "village": prop.village, "survey_no": prop.survey_no, "khata_no": prop.khata_no, "address": prop.address, "pincode": prop.pincode,
        "land_use": prop.land_use, "area_sqm": prop.area_sqm, "current_owner": prop.current_owner, "data_source": prop.data_source,
        "is_mock": prop.is_mock, "datasets_checked": prop.datasets_checked, "last_refreshed_at": prop.last_refreshed_at.isoformat() if prop.last_refreshed_at else None,
        "centroid": property_centroid(prop),
    }
    if not brief:
        out["geometry"] = property_geojson(prop)
    return out


def serialize_record(r: LandRecord) -> dict:
    return {
        "id": r.id, "record_type": r.record_type, "local_name": r.local_name, "status": r.status, "source": r.source,
        "source_office": r.source_office, "source_reference": r.source_reference,
        "period_from": r.period_from.isoformat() if r.period_from else None, "period_to": r.period_to.isoformat() if r.period_to else None,
        "data": r.data, "is_mock": r.is_mock, "retrieved_at": r.retrieved_at.isoformat(),
    }


def get_records(db: Session, prop: Property, record_types: list[str] | None = None) -> list[LandRecord]:
    stmt = select(LandRecord).where(LandRecord.property_id == prop.id)
    if record_types:
        state = STATES[prop.state_code]
        stmt = stmt.where(LandRecord.record_type.in_([expand_record_type(state, t) for t in record_types]))
    return list(db.scalars(stmt.order_by(LandRecord.record_type)))


def get_transfers(db: Session, prop: Property) -> list[OwnershipTransfer]:
    return list(db.scalars(select(OwnershipTransfer).where(OwnershipTransfer.property_id == prop.id).order_by(OwnershipTransfer.seq)))


def get_encumbrances(db: Session, prop: Property) -> list[Encumbrance]:
    return list(db.scalars(select(Encumbrance).where(Encumbrance.property_id == prop.id).order_by(Encumbrance.created_on)))


def get_litigation(db: Session, prop: Property) -> list[LitigationCase]:
    return list(db.scalars(select(LitigationCase).where(LitigationCase.property_id == prop.id).order_by(LitigationCase.filed_on)))


def serialize_transfer(t: OwnershipTransfer) -> dict:
    return {"seq": t.seq, "transfer_date": t.transfer_date.isoformat(), "transfer_type": t.transfer_type, "from_party": t.from_party, "to_party": t.to_party,
            "deed_no": t.deed_no, "registration_office": t.registration_office, "consideration_inr": t.consideration_inr,
            "guideline_value_inr": t.guideline_value_inr, "area_sqm": t.area_sqm, "mutated": t.mutated, "is_mock": t.is_mock}


def serialize_encumbrance(e: Encumbrance) -> dict:
    return {"id": e.id, "kind": e.kind, "holder": e.holder, "amount_inr": e.amount_inr, "created_on": e.created_on.isoformat(),
            "released_on": e.released_on.isoformat() if e.released_on else None, "deed_no": e.deed_no, "status": e.status, "is_mock": e.is_mock}


def serialize_litigation(c: LitigationCase) -> dict:
    return {"id": c.id, "court": c.court, "case_no": c.case_no, "case_type": c.case_type, "parties": c.parties, "status": c.status,
            "filed_on": c.filed_on.isoformat(), "next_hearing": c.next_hearing.isoformat() if c.next_hearing else None, "is_mock": c.is_mock}


def snapshot_hash(db: Session, prop: Property) -> str:
    payload = {
        "owner": prop.current_owner,
        "transfers": [serialize_transfer(t) for t in get_transfers(db, prop)],
        "enc": [{k: v for k, v in serialize_encumbrance(e).items() if k != "id"} for e in get_encumbrances(db, prop)],
        "lit": [{k: v for k, v in serialize_litigation(c).items() if k != "id"} for c in get_litigation(db, prop)],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
