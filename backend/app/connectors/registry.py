from app.connectors.base import LandRecordConnector, NoLiveSourceError
from app.connectors.mock import MockConnector
from app.connectors.partner import PartnerApiConnector
from app.connectors.states import STATES
from app.connectors.surepass import SurepassConnector
from app.core.config import get_settings

_connectors: list[LandRecordConnector] | None = None


def connectors() -> list[LandRecordConnector]:
    global _connectors
    if _connectors is None:
        _connectors = [SurepassConnector(), PartnerApiConnector(), MockConnector()]
    return _connectors


def reset_connectors() -> None:
    global _connectors
    _connectors = None


def live_connector_for(state_code: str) -> LandRecordConnector | None:
    return next((c for c in connectors() if not c.is_mock and c.supports(state_code)), None)


def connector_for(state_code: str) -> LandRecordConnector:
    """Use a configured live connector. Fall back to labelled sample data only when it is enabled."""
    live = live_connector_for(state_code)
    if live:
        return live
    if get_settings().sample_data:
        for c in connectors():
            if c.is_mock and c.supports(state_code):
                return c
    name = STATES[state_code].name if state_code in STATES else state_code
    raise NoLiveSourceError(f"No live land-record source is connected for {name} yet.")


def coverage() -> list[dict]:
    out = []
    for s in STATES.values():
        live = live_connector_for(s.code)
        sample = get_settings().sample_data
        out.append({
            "state_code": s.code, "state": s.name, "revenue_portal": s.revenue_portal, "registration_portal": s.registration_portal,
            "ror_name": s.ror_name, "urban_record": s.urban_record, "ec_years_online": s.ec_years_online, "languages": list(s.languages),
            "districts": [d.name for d in s.districts], "connector": live.id if live else ("mock" if sample else None), "live": live is not None, "available": live is not None or sample,
            "documents": ["EC", s.ror_name, s.urban_record, "Certified Sale Deed", "Mutation Extract", "Survey Sketch"],
        })
    return out
