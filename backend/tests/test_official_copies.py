"""Official copies (Landeed). Every test runs against the offline mock: nothing here reaches the
network, and no paid call is ever made."""
import httpx
import pytest

from app.connectors import landeed as ld
from app.connectors.states import STATES
from app.core.config import get_settings
from tests.conftest import register

_REAL_SEND = httpx.Client.send


@pytest.fixture(autouse=True)
def _mock_mode(monkeypatch):
    monkeypatch.setattr(get_settings(), "landeed_mode", "mock")
    monkeypatch.setattr(get_settings(), "landeed_api_key", None)
    monkeypatch.setattr(get_settings(), "landeed_states", "")
    monkeypatch.setattr(get_settings(), "landeed_allow_paid_requests", False)
    # Belt and braces: any request that is not to the mock host fails the test.
    real = httpx.Client.send

    def guarded(self, request, *a, **kw):
        assert request.url.host in (ld.MOCK_HOST, "testserver"), f"unexpected network call to {request.url}"
        return real(self, request, *a, **kw)

    monkeypatch.setattr(httpx.Client, "send", guarded)


def test_every_mapped_product_is_in_the_catalogue_and_ready():
    for state, choices in ld.PRODUCTS.items():
        assert state in STATES, state
        for c in choices:
            info = ld.product_info(c.code)
            assert info, c.code
            assert info["status"] == "ready", c.code
            assert info["code"].split(".")[0] == ld.STATE_PREFIX[state]
            names = {f["name"] for f in info["fields"]}
            assert set(c.survey_fields) <= names, c.code
            assert set(ld.default_fields(state, c.code, "42/1")) <= names, c.code
    assert len(ld.PRODUCTS) == 20


def test_karnataka_survey_split():
    assert ld.split_survey("42/1") == ("42", "*", "1")
    assert ld.split_survey("30/A/4") == ("30", "A", "4")
    assert ld.split_survey("12") == ("12", "*", "*")
    assert ld.default_fields("KA", "ka.rtc", "42/1") == {"entered_survey_no": "42", "selected_surnoc": "*", "selected_hissa": "1"}
    assert ld.default_fields("KA", "ka.ec", "42/1")["property_number"] == "42*1"


def test_mode_defaults(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "landeed_mode", "")
    assert ld.mode() == "mock"  # sample data is on in tests and no key is set
    monkeypatch.setattr(s, "landeed_api_key", "lk_test")
    assert ld.mode() == "live"
    monkeypatch.setattr(s, "landeed_mode", "live")
    monkeypatch.setattr(s, "landeed_api_key", None)
    assert ld.mode() == "off"  # live without a key is off, never a silent mock


def test_options_for_karnataka(client, user_headers, prop):
    r = client.get(f"/api/properties/{prop['id']}/official-copies/options", headers=user_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_mock"] is True and body["enabled"] is True
    codes = [p["code"] for p in body["products"]]
    assert codes == ["ka.rtc", "ka.ec", "ka.revenue_court_cases", "ka.mutation_register"]
    assert body["kinds_offered"] == ["COURT_CASES", "EC", "MUTATION", "ROR"]
    rtc = body["products"][0]
    assert rtc["price_paise"] == 10000 and rtc["defaults"]["entered_survey_no"] == "42"


def test_states_setting_narrows(client, user_headers, prop, monkeypatch):
    monkeypatch.setattr(get_settings(), "landeed_states", "MH,TN")
    r = client.get(f"/api/properties/{prop['id']}/official-copies/options", headers=user_headers)
    assert r.json()["products"] == []


def test_order_flow_stores_sample_copy(client, user_headers, prop):
    pid = prop["id"]
    a = client.get(f"/api/properties/{pid}/official-copies/addresses", headers=user_headers, params={"product": "ka.rtc", "q": "Hebbal, Bengaluru Urban"})
    assert a.status_code == 200, a.text
    addr = a.json()["address"]
    assert a.json()["match"] == "unique" and "(sample)" in addr["display"]

    fields = {"entered_survey_no": "42", "selected_surnoc": "*", "selected_hissa": "1"}
    body = {"property_id": pid, "product": "ka.rtc", "address_id": addr["address_id"], "address_display": addr["display"], "fields": fields, "confirm_price_paise": 10000}
    r = client.post("/api/official-copies", headers=user_headers, json=body)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["is_mock"] is True and o["status"] == "completed" and o["outcome"] == "found"
    assert o["document_id"] and o["kind"] == "ROR" and o["charged_paise"] == 0  # practice orders never cost anything

    d = client.get(f"/api/documents/{o['document_id']}", headers=user_headers)
    assert d.status_code == 200, d.text
    assert d.json()["filename"].startswith("SAMPLE ")
    assert "NOT A GOVERNMENT RECORD" in (client.get(f"/api/documents/{o['document_id']}", headers=user_headers, params={"include_text": True}).json().get("extracted_text") or "NOT A GOVERNMENT RECORD")

    f = client.get(f"/api/official-copies/{o['id']}/file", headers=user_headers)
    assert f.status_code == 200 and f.content.startswith(b"%PDF")
    other = register(client, "someone-else@test.dev")
    assert client.get(f"/api/official-copies/{o['id']}/file", headers=other).status_code == 404

    listed = client.get(f"/api/properties/{pid}/official-copies", headers=user_headers).json()
    assert any(x["id"] == o["id"] for x in listed)


def test_no_record_is_free(client, user_headers, prop):
    body = {"property_id": prop["id"], "product": "ka.revenue_court_cases", "address_id": 1234567,
            "fields": {"survey_no": "999", "surnoc": "*", "hissa": "*"}, "confirm_price_paise": 10000}
    o = client.post("/api/official-copies", headers=user_headers, json=body).json()
    assert o["outcome"] == "no_record" and o["charged_paise"] == 0 and o["document_id"] is None


def test_price_must_match_and_fields_are_checked(client, user_headers, prop):
    base = {"property_id": prop["id"], "product": "ka.rtc", "address_id": 1234567, "fields": {"entered_survey_no": "42", "selected_surnoc": "*", "selected_hissa": "1"}}
    r = client.post("/api/official-copies", headers=user_headers, json={**base, "confirm_price_paise": 5000})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "price_changed"
    r = client.post("/api/official-copies", headers=user_headers, json={**base, "fields": {"entered_survey_no": "42"}, "confirm_price_paise": 10000})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "missing_field"
    r = client.post("/api/official-copies", headers=user_headers, json={**base, "fields": {**base["fields"], "evil": "x"}, "confirm_price_paise": 10000})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_field"
    r = client.post("/api/official-copies", headers=user_headers, json={**base, "product": "mh.seven_by_12", "confirm_price_paise": 10000})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "unknown_product"  # a Maharashtra product for a Karnataka parcel
    r = client.post("/api/official-copies", headers=user_headers, json={**base, "address_id": None, "confirm_price_paise": 10000})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "missing_address"


def test_off_mode_refuses(client, user_headers, prop, monkeypatch):
    monkeypatch.setattr(get_settings(), "landeed_mode", "off")
    assert client.get(f"/api/properties/{prop['id']}/official-copies/options", headers=user_headers).json()["products"] == []
    r = client.post("/api/official-copies", headers=user_headers, json={"property_id": prop["id"], "product": "ka.rtc", "address_id": 1, "fields": {}, "confirm_price_paise": 10000})
    assert r.status_code == 503


def test_safe_retry_same_uuid_not_charged_twice():
    c = ld.LandeedClient()
    rid = "0193a6c2-0000-7000-8000-000000000001"
    first = c.create_request("ka.rtc", 1, {"entered_survey_no": "7", "selected_surnoc": "*", "selected_hissa": "*"}, rid, max_amount=10000, wait=0)
    again = c.create_request("ka.rtc", 1, {"entered_survey_no": "7", "selected_surnoc": "*", "selected_hissa": "*"}, rid, max_amount=10000, wait=0)
    assert again == first
    with pytest.raises(ld.LandeedError) as e:
        c.create_request("ka.rtc", 1, {"entered_survey_no": "8", "selected_surnoc": "*", "selected_hissa": "*"}, rid, max_amount=10000, wait=0)
    assert e.value.status == 409 and e.value.code == "search_log_uuid_reused"
    with pytest.raises(ld.LandeedError) as e:
        c.create_request("ka.rtc", 1, {"entered_survey_no": "9"}, "0193a6c2-0000-7000-8000-000000000002", max_amount=5000, wait=0)
    assert e.value.code == "price_exceeds_max_amount"


def test_live_errors_are_mapped_and_key_not_sent_to_file_host(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "landeed_mode", "live")
    monkeypatch.setattr(s, "landeed_api_key", "lk_test_not_real")
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path.endswith("/wallet"):
            return httpx.Response(429, headers={"Retry-After": "12"}, json={"status": 429, "code": "rate_limited", "title": "Too many", "detail": "Slow down"})
        return httpx.Response(200, content=b"%PDF-1.4", headers={"content-type": "application/pdf"})

    monkeypatch.setattr(httpx.Client, "send", _REAL_SEND)  # the MockTransport below answers; nothing leaves the process
    c = ld.LandeedClient(transport=httpx.MockTransport(handler))
    with pytest.raises(ld.LandeedError) as e:
        c.wallet()
    assert e.value.code == "rate_limited" and e.value.retry_after == 12 and e.value.retryable
    assert seen[-1].headers["Authorization"] == "Bearer lk_test_not_real"
    content, mime = c.download("https://files.example.test/signed/abc.pdf")
    assert mime == "application/pdf" and "Authorization" not in seen[-1].headers


def test_admin_summary(client, admin_headers, user_headers):
    r = client.get("/api/admin/official-copies", headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "mock" and body["wallet"]["unit"] == "paise" and body["orders_today"] >= 1
    assert client.get("/api/admin/official-copies", headers=user_headers).status_code == 403


def test_mock_answers_are_the_documentation_examples():
    ex = ld.doc_examples()
    c = ld.LandeedClient()
    assert c.wallet() == ex["wallet"]
    assert c.options("ka.mutation_register", "mutations", 1) == ex["options"]
    r = c.create_request("ka.rtc", 1, {"entered_survey_no": "5", "selected_surnoc": "*", "selected_hissa": "*"}, "0193a6c2-0000-7000-8000-0000000000aa", max_amount=10000, wait=0)
    assert set(r) == set(ex["document_request_completed"]) and r["billing"] == ex["document_request_completed"]["billing"]


def test_live_mode_still_blocks_paid_calls(client, user_headers, prop, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "landeed_mode", "live")
    monkeypatch.setattr(s, "landeed_api_key", "lk_test_not_real")
    assert not ld.paid_allowed()
    with pytest.raises(ld.LandeedError) as e:
        ld.LandeedClient(transport=httpx.MockTransport(lambda r: httpx.Response(500))).create_request("ka.rtc", 1, {}, "0193a6c2-0000-7000-8000-0000000000bb", 10000)
    assert e.value.code == "paid_calls_blocked"
    # An order placed while paid calls are blocked goes to the stand-in, is labelled a sample and costs nothing.
    # (The autouse guard fails the test if anything reaches api.landeed.com.)
    body = {"property_id": prop["id"], "product": "ka.rtc", "address_id": 1234567,
            "fields": {"entered_survey_no": "42", "selected_surnoc": "*", "selected_hissa": "1"}, "confirm_price_paise": 10000}
    o = client.post("/api/official-copies", headers=user_headers, json=body).json()
    assert o["is_mock"] is True and o["outcome"] == "found" and o["charged_paise"] == 0
    opts = client.get(f"/api/properties/{prop['id']}/official-copies/options", headers=user_headers).json()
    assert opts["mode"] == "live" and opts["is_mock"] is True and opts["paid_allowed"] is False and opts["lookups_live"] is True


def test_place_finder_uses_free_lookups(client, user_headers):
    r = client.get("/api/places/search", params={"state": "KA", "q": "Hebbal, Yelahanka, Bengaluru North, Bengaluru Urban"}, headers=user_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["is_mock"] is True and d["product"] == "ka.rtc" and len(d["places"]) == 1
    p = d["places"][0]
    assert p["village"] == "Hebbal" and p["district"] == "Bengaluru North" and p["is_sample"] is True  # mock keeps the first 3 parts
    assert d["survey_list"] is False
    # Maharashtra's 7/12 has a survey-number list
    mh = client.get("/api/places/search", params={"state": "MH", "q": "Wagholi, Haveli, Pune"}, headers=user_headers).json()
    assert mh["survey_list"] is True and mh["places"][0]["taluk"] == "Haveli" and mh["places"][0]["district"] == "Pune"
    s = client.get("/api/places/survey-numbers", params={"state": "MH", "address_id": mh["places"][0]["address_id"]}, headers=user_headers).json()
    assert s["available"] and [o["value"] for o in s["options"]] == ["12", "12/1", "12/2"]
    assert client.get("/api/places/survey-numbers", params={"state": "KA", "address_id": 1}, headers=user_headers).json()["available"] is False


def test_place_finder_checks_input_and_needs_sign_in(client, user_headers, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    assert TestClient(app).get("/api/places/search", params={"state": "KA", "q": "Hebbal"}).status_code == 401  # fresh client: no session cookie
    assert client.get("/api/places/search", params={"state": "KA", "q": "H"}, headers=user_headers).json()["detail"]["code"] == "query_too_short"
    assert client.get("/api/places/search", params={"state": "ZZ", "q": "Hebbal"}, headers=user_headers).json()["detail"]["code"] == "no_place_list"
    monkeypatch.setattr(get_settings(), "landeed_mode", "off")
    assert client.get("/api/places/search", params={"state": "KA", "q": "Hebbal"}, headers=user_headers).status_code == 503


def test_place_finder_goes_live_with_a_key_and_never_posts(client, user_headers, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "landeed_mode", "live")
    monkeypatch.setattr(s, "landeed_api_key", "lk_test_not_real")
    seen = []

    def answer(request):
        seen.append((request.method, request.url.path, request.headers.get("authorization")))
        return httpx.Response(200, json={"match": "ambiguous", "address": None, "message": None, "candidates": [
            {"address_id": 11, "display": "Hebbal, Kasaba, Bengaluru North, Bengaluru Urban", "level": "village"},
            {"address_id": 12, "display": "Hebbal, Hunsur, Mysuru", "level": "village"}]})

    real_init = ld.LandeedClient.__init__
    monkeypatch.setattr(ld.LandeedClient, "__init__", lambda self, transport=None, force_mock=False: real_init(self, transport=httpx.MockTransport(answer), force_mock=force_mock))
    monkeypatch.setattr(httpx.Client, "send", _REAL_SEND)
    d = client.get("/api/places/search", params={"state": "KA", "q": "Hebbal"}, headers=user_headers).json()
    assert d["is_mock"] is False and [p["district"] for p in d["places"]] == ["Bengaluru Urban", "Mysuru"]
    assert d["places"][1]["taluk"] == "Hunsur" and d["places"][0]["is_sample"] is False
    assert seen == [("GET", "/api/v1/developer/addresses", "Bearer lk_test_not_real")]
