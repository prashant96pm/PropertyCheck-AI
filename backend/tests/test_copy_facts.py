"""Reading official copies into the risk data. Practice mode only: nothing leaves the process."""
import json

import httpx
import pytest

from app.ai import llm
from app.connectors import landeed as ld
from app.core.config import get_settings
from app.db import SessionLocal
from app.models import Property
from app.services import copy_facts

_REAL_SEND = httpx.Client.send


@pytest.fixture(autouse=True)
def _practice(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "landeed_mode", "mock")
    monkeypatch.setattr(s, "landeed_api_key", None)
    monkeypatch.setattr(s, "landeed_states", "")
    monkeypatch.setattr(s, "landeed_allow_paid_requests", False)

    def guarded(self, request, *a, **kw):
        assert request.url.host in (ld.MOCK_HOST, "testserver"), f"unexpected network call to {request.url}"
        return _REAL_SEND(self, request, *a, **kw)

    monkeypatch.setattr(httpx.Client, "send", guarded)


@pytest.fixture(scope="module")
def parcel(client, user_headers):
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Karnataka", "district": "Mysuru", "village": "Copypura", "survey_no": "77/2"})
    assert r.status_code == 200, r.text
    return r.json()["property"]


def _order(client, headers, pid, product, fields):
    r = client.post("/api/official-copies", headers=headers, json={"property_id": pid, "product": product, "address_id": 1234567, "fields": fields, "confirm_price_paise": 10000})
    assert r.status_code == 200, r.text
    return r.json()


def test_rules_reader():
    assert copy_facts.rules_extract("ROR", "Owner: Ravi Kumar\nOwner: Asha Rao\nGovernment land: No")["owners"] == ["Ravi Kumar", "Asha Rao"]
    ec = copy_facts.rules_extract("EC", "Period: 1996-01-01 to 2026-12-19\nEntry: 2015-03-02 | Sale deed | A | B | HEB-1-2015 | 4,50,000\nEntry: 2018-06-01 | Mortgage | B | SBI | M-9 | 2000000")
    assert ec["period_from"] == "1996-01-01" and len(ec["entries"]) == 2 and ec["entries"][0]["consideration_inr"] == 450000
    assert copy_facts.rules_extract("EC", "Nil encumbrance for the period")["nil_encumbrance"] is True
    assert copy_facts.rules_extract("COURT_CASES", "No cases found")["none_found"] is True
    assert copy_facts.rules_extract("MUTATION", "Mutation: MR-1 | 2016-01-01 | A | B | HEB-1 | pending")["entries"][0]["status"] == "pending"
    assert copy_facts.extract("EC", "a scanned page with nothing useful", "Karnataka") == ({}, "none")


def test_gemini_reader_is_used_when_on(monkeypatch):
    monkeypatch.setattr(llm, "enabled", lambda: True)
    monkeypatch.setattr(llm, "generate", lambda *a, **k: json.dumps({"owners": ["Meena Devi"], "extent": "1 acre", "land_classification": "Dry", "government_land": False, "liabilities": [], "survey_no": "12"}))
    facts, method = copy_facts.extract("ROR", "some RTC text", "Karnataka")
    assert method == "gemini" and facts["owners"] == ["Meena Devi"]


def test_copies_feed_the_risk_data_and_survive_refresh(client, user_headers, parcel):
    pid = parcel["id"]
    with SessionLocal() as db:  # pretend the connector checked the revenue record only
        p = db.get(Property, pid)
        p.datasets_checked = ["ROR"]
        db.commit()
    before = client.get(f"/api/properties/{pid}/encumbrances", headers=user_headers).json()
    lit_before = client.get(f"/api/properties/{pid}/litigation", headers=user_headers).json()
    risk = client.post(f"/api/properties/{pid}/assess", headers=user_headers).json()
    assert "EC_NOT_CHECKED" in {f["code"] for f in risk["factors"]}

    ec = _order(client, user_headers, pid, "ka.ec", {"property_number": "77*2"})
    assert ec["facts_status"] == "applied" and ec["read_by"] == "rules" and ec["charged_paise"] == 0
    cases = _order(client, user_headers, pid, "ka.revenue_court_cases", {"survey_no": "77", "surnoc": "*", "hissa": "2"})
    assert cases["facts_status"] == "applied"
    rtc = _order(client, user_headers, pid, "ka.rtc", {"entered_survey_no": "77", "selected_surnoc": "*", "selected_hissa": "2"})
    assert rtc["facts_status"] == "applied" and rtc["facts"]["owners"]

    prop = client.get(f"/api/properties/{pid}", headers=user_headers).json()
    prop = prop.get("property", prop)
    assert set(prop["datasets_checked"]) >= {"EC", "LITIGATION", "ROR"}
    records = client.get(f"/api/properties/{pid}/records", headers=user_headers).json()
    records = records.get("records", records)
    names = {r["record_type"]: r["local_name"] for r in records}
    assert names["EC"].endswith("(official copy)") and names["RTC"].endswith("(official copy)")
    after = client.get(f"/api/properties/{pid}/encumbrances", headers=user_headers).json()
    after = after.get("encumbrances", after)
    before = before.get("encumbrances", before)
    assert len(after) == len(before)  # the sample copy round-trips the same charges
    lit_after = client.get(f"/api/properties/{pid}/litigation", headers=user_headers).json()
    assert len(lit_after.get("cases", lit_after)) == len(lit_before.get("cases", lit_before))

    risk = client.post(f"/api/properties/{pid}/assess", headers=user_headers).json()
    codes = {f["code"] for f in risk["factors"]}
    assert "EC_NOT_CHECKED" not in codes and "LITIGATION_NOT_CHECKED" not in codes

    client.post(f"/api/properties/{pid}/refresh", headers=user_headers)
    records = client.get(f"/api/properties/{pid}/records", headers=user_headers).json()
    records = records.get("records", records)
    assert {r["record_type"]: r["local_name"] for r in records}["EC"].endswith("(official copy)")  # copies outrank a reload


def test_unreadable_copy_needs_review_and_changes_nothing(client, user_headers, parcel, monkeypatch):
    monkeypatch.setattr(copy_facts, "extract", lambda *a: ({}, "none"))
    o = _order(client, user_headers, parcel["id"], "ka.mutation_register", {"entered_survey_no": "77", "selected_identifier": "MR-1", "selected_survey_no": "77/2"})
    assert o["facts_status"] == "needs_review" and o["facts"] is None
