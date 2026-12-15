"""Pan-India property search over indexed parcels (+ connector retrieval for exact revenue IDs)."""
from __future__ import annotations

from geoalchemy2 import Geography
from sqlalchemy import cast, func, or_, select
from sqlalchemy.orm import Session

from app.connectors.states import resolve_state
from app.models import Property


def search_properties(db: Session, *, q: str | None = None, state: str | None = None, district: str | None = None, village: str | None = None,
                      survey_no: str | None = None, owner: str | None = None, khata_no: str | None = None, ulpin: str | None = None,
                      lat: float | None = None, lng: float | None = None, radius_m: float | None = None,
                      bbox: tuple[float, float, float, float] | None = None, limit: int = 25, offset: int = 0) -> tuple[list[Property], int]:
    stmt = select(Property)
    if state:
        st = resolve_state(state)
        if st:
            stmt = stmt.where(Property.state_code == st.code)
    if district:
        stmt = stmt.where(Property.district.ilike(f"%{district}%"))
    if village:
        stmt = stmt.where(Property.village.ilike(f"%{village}%"))
    if survey_no:
        stmt = stmt.where(Property.survey_no.ilike(f"{survey_no.strip()}%"))
    if khata_no:
        stmt = stmt.where(Property.khata_no == khata_no.strip())
    if ulpin:
        stmt = stmt.where(Property.ulpin == ulpin.strip())
    order = [Property.created_at.desc()]
    if owner:
        stmt = stmt.where(or_(Property.current_owner.ilike(f"%{owner}%"), func.similarity(Property.current_owner, owner) > 0.3))
        order = [func.similarity(Property.current_owner, owner).desc()]
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Property.address.ilike(like), Property.current_owner.ilike(like), Property.survey_no.ilike(like),
                              Property.village.ilike(like), Property.district.ilike(like), func.similarity(Property.address, q) > 0.2))
        order = [func.similarity(Property.address, q).desc()] + order
    if lat is not None and lng is not None and radius_m:
        pt = func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326)
        stmt = stmt.where(func.ST_DWithin(cast(Property.centroid, Geography), cast(pt, Geography), radius_m))
        order = [func.ST_Distance(cast(Property.centroid, Geography), cast(pt, Geography))]
    if bbox:
        stmt = stmt.where(func.ST_Intersects(Property.geom, func.ST_MakeEnvelope(*bbox, 4326)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = list(db.scalars(stmt.order_by(*order).limit(limit).offset(offset)))
    return rows, total or 0


def nearby(db: Session, prop: Property, radius_m: float = 3000, limit: int = 10) -> list[tuple[Property, float]]:
    if prop.centroid is None:
        return []
    dist = func.ST_Distance(cast(Property.centroid, Geography), cast(prop.centroid, Geography))
    rows = db.execute(select(Property, dist).where(Property.id != prop.id, func.ST_DWithin(cast(Property.centroid, Geography), cast(prop.centroid, Geography), radius_m))
                      .order_by(dist).limit(limit)).all()
    return [(p, float(d)) for p, d in rows]
