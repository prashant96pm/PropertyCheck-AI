"""Live-source behaviour: sample data switch, Surepass connector, and risk scoring on partial data."""
import httpx
import pytest

from app.connectors import registry, surepass
from app.core.config import get_settings


class _Resp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


LAND = {"success": True, "status_code": 200, "data": {
    "client_id": "land_abc123", "owner_details": [{"owner_name": "Ramesh Gowda"}, {"owner_name": "Lakshmi Gowda"}],
    "khata_number": "118", "land_type": "Agricultural (dry)", "area_in_acres": "1.5", "taluk": "Hoskote"}}
CASES = {"success": True, "data": {"cases": [
    {"cnr_number": "KABU010012342024", "court_name": "Civil Judge, Bengaluru Rural", "case_type": "O.S.", "petitioner": "Suresh Kumar",
     "respondent": "Ramesh Gowda", "case_status": "Pending", "filing_date": "12-03-2024", "district": "Bengaluru Rural"},
    {"cnr_number": "KABU010099992020", "court_name": "Civil Judge, Mysuru", "case_type": "O.S.", "petitioner": "Ramesh Gowda",
     "respondent": "Someone", "case_status": "Pending", "filing_date": "2020-01-01", "district": "Mysuru"},  # other district
    {"cnr_number": "KABU010055552021", "court_name": "Civil Judge, Bengaluru Rural", "case_type": "O.S.", "petitioner": "Ramesh Kumar",
     "respondent": "X", "case_status": "Disposed", "filing_date": "2021-01-01", "district": "Bengaluru Rural"},  # different person
]}}


@pytest.fixture
def live_settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "surepass_api_token", "test-token")
    monkeypatch.setattr(s, "surepass_land_record_path", "land-record/fetch")
    monkeypatch.setattr(s, "surepass_ecourts_path", "ecourts/search")
    monkeypatch.setattr(s, "surepass_land_states", "KA")
    monkeypatch.setattr(s, "sample_data_enabled", False)
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append((url, json, headers))
        if url.endswith("land-record/fetch"):
            if json["survey_number"] == "999":
                return _Resp(422, {"success": False, "message": "No record found"})
            return _Resp(200, LAND)
        return _Resp(200, CASES)

    monkeypatch.setattr(surepass.httpx, "post", fake_post)
    registry.reset_connectors()
    yield calls
    registry.reset_connectors()


def test_sample_data_off_without_live_source(client, user_headers, monkeypatch):
    monkeypatch.setattr(get_settings(), "sample_data_enabled", False)
    registry.reset_connectors()
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Punjab", "district": "Ludhiana", "village": "Dehlon", "survey_no": "7"})
    assert r.status_code == 422 and "No live land-record source" in r.json()["detail"]
    cov = {s["state_code"]: s for s in client.get("/api/meta/coverage").json()["states"]}
    assert cov["PB"]["available"] is False and cov["PB"]["live"] is False and cov["PB"]["connector"] is None
    registry.reset_connectors()


def test_sample_data_default_off_in_production():
    from app.core.config import Settings
    assert Settings(environment="test").sample_data is True
    assert Settings(environment="production", jwt_secret="x" * 40, cookie_secure=True).sample_data is False
    assert Settings(environment="production", sample_data_enabled=True).sample_data is True


def test_surepass_retrieve_and_risk(client, user_headers, live_settings):
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Karnataka", "district": "Bengaluru Rural", "village": "Nandagudi", "survey_no": "88/2"})
    assert r.status_code == 200, r.text
    p = r.json()["property"]
    assert p["is_mock"] is False and p["data_source"] == "surepass"
    assert p["current_owner"] == "Ramesh Gowda, Lakshmi Gowda"
    assert p["datasets_checked"] == ["LITIGATION", "ROR"]
    assert round(p["area_sqm"]) == 6070 and p["khata_no"] == "118"
    recs = r.json()["records"]
    assert len(recs) == 1 and recs[0]["record_type"] == "RTC" and recs[0]["source_reference"] == "land_abc123"
    assert not recs[0]["is_mock"]

    url, body, headers = live_settings[0]
    assert url == "https://kyc-api.surepass.io/api/v1/land-record/fetch" and headers["Authorization"] == "Bearer test-token"
    assert body["state"] == "Karnataka" and body["survey_number"] == "88/2"

    lit = client.get(f"/api/properties/{p['id']}/litigation", headers=user_headers).json()["items"]
    assert [c["case_no"] for c in lit] == ["KABU010012342024"]  # other district and other person filtered out

    ra = client.post(f"/api/properties/{p['id']}/assess", headers=user_headers).json()
    codes = {f["code"] for f in ra["factors"]}
    assert "EC_NOT_CHECKED" in codes and "PENDING_LITIGATION" in codes and "SHORT_CHAIN" not in codes
    assert ra["verdict"] != "CLEAR"
    assert "not checked" in ra["summary"]


def test_surepass_not_found_and_bad_token(client, user_headers, live_settings, monkeypatch):
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Karnataka", "district": "Bengaluru Rural", "village": "Nandagudi", "survey_no": "999"})
    assert r.status_code == 502 and "No record found" in r.json()["detail"]
    monkeypatch.setattr(surepass.httpx, "post", lambda *a, **k: _Resp(401, {"message": "Invalid token"}))
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Karnataka", "district": "Bengaluru Rural", "village": "Nandagudi", "survey_no": "77"})
    assert r.status_code == 502 and "rejected the API token" in r.json()["detail"]


def test_clean_live_result_is_never_clear(client, user_headers, live_settings, monkeypatch):
    def post(url, json=None, headers=None, timeout=None):
        if url.endswith("ecourts/search"):
            raise httpx.ConnectError("down")
        return _Resp(200, {"success": True, "data": {"owner_name": "Anita Rao", "land_type": "Residential"}})
    monkeypatch.setattr(surepass.httpx, "post", post)
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Karnataka", "district": "Bengaluru Urban", "village": "Yelahanka", "survey_no": "5"})
    p = r.json()["property"]
    assert p["datasets_checked"] == ["ROR"]
    ra = client.post(f"/api/properties/{p['id']}/assess", headers=user_headers).json()
    codes = {f["code"] for f in ra["factors"]}
    assert {"EC_NOT_CHECKED", "LITIGATION_NOT_CHECKED"} <= codes and ra["verdict"] != "CLEAR"
