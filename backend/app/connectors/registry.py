from app.connectors.base import LandRecordConnector
from app.connectors.mock import MockConnector
from app.connectors.partner import PartnerApiConnector
from app.connectors.states import STATES

_connectors: list[LandRecordConnector] | None = None


def connectors() -> list[LandRecordConnector]:
    global _connectors
    if _connectors is None:
        _connectors = [PartnerApiConnector(), MockConnector()]
    return _connectors


def connector_for(state_code: str) -> LandRecordConnector:
    """Prefer a configured live connector; fall back to the labelled mock connector."""
    for c in connectors():
        if c.supports(state_code):
            return c
    raise LookupError(f"No connector supports state {state_code}")


def coverage() -> list[dict]:
    out = []
    for s in STATES.values():
        c = connector_for(s.code)
        out.append({
            "state_code": s.code, "state": s.name, "revenue_portal": s.revenue_portal, "registration_portal": s.registration_portal,
            "ror_name": s.ror_name, "urban_record": s.urban_record, "ec_years_online": s.ec_years_online,
            "districts": [d.name for d in s.districts], "connector": c.id, "live": not c.is_mock,
            "documents": ["EC", s.ror_name, s.urban_record, "Certified Sale Deed", "Mutation Extract", "Survey Sketch"],
        })
    return out
