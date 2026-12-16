def test_assistant_fallback_with_citations_and_memory(client, user_headers, prop):
    c = client.post("/api/assistant/conversations", headers=user_headers, json={"property_id": prop["id"]}).json()
    r = client.post(f"/api/assistant/conversations/{c['id']}/messages", headers=user_headers, json={"content": "Show the title chain and any mortgage"}).json()
    msg = r["message"]
    assert "Title chain" in msg["content"] and "SAMPLE" in msg["content"]
    assert msg["citations"] and msg["tool_calls"][0]["engine"] == "rules"
    r = client.post(f"/api/assistant/conversations/{c['id']}/messages", headers=user_headers, json={"content": "Remember that my loan sanction is from SBI"}).json()
    assert "remember" in r["message"]["content"].lower()
    mem = client.get("/api/assistant/memory", headers=user_headers).json()
    assert any("SBI" in m["fact"] for m in mem)
    owner = prop["current_owner"]
    r = client.post(f"/api/assistant/conversations/{c['id']}/messages", headers=user_headers, json={"content": f"Is {owner} the owner?"}).json()
    assert "Ownership check" in r["message"]["content"]
    conv = client.get(f"/api/assistant/conversations/{c['id']}", headers=user_headers).json()
    assert len(conv["messages"]) == 6 and conv["title"] != "New conversation"


def test_assistant_without_property(client, user_headers):
    c = client.post("/api/assistant/conversations", headers=user_headers, json={}).json()
    r = client.post(f"/api/assistant/conversations/{c['id']}/messages", headers=user_headers, json={"content": "hello"}).json()
    assert "survey number" in r["message"]["content"]


def test_document_intelligence_cross_check(client, user_headers, prop):
    deed = (f"SALE DEED\nThis deed of sale is executed at Bengaluru. Document No: FAKE-1999-001\n"
            f"Vendor: Shri Ramesh Kumar\nPurchaser: Shri Totally Different Person\nSurvey No. {prop['survey_no']} measuring 2400 sq ft. "
            f"Consideration Rs. 45,00,000 paid on 12/03/2019.")
    r = client.post("/api/documents", headers=user_headers, data={"property_id": prop["id"]}, files={"file": ("deed.txt", deed.encode(), "text/plain")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["doc_type"] == "SALE_DEED"
    assert d["extracted_fields"]["survey_no"] == prop["survey_no"]
    checks = {c["field"]: c["status"] for c in d["cross_checks"]}
    assert checks["survey_no"] == "match" and checks["purchaser"] == "mismatch" and checks["registration_no"] == "not_found"
    a = client.post(f"/api/properties/{prop['id']}/assess", headers=user_headers).json()
    assert any(f["code"] == "FRAUD_DOC_MISMATCH" for f in a["factors"])
    assert client.post("/api/documents", headers=user_headers, files={"file": ("x.exe", b"MZ", "application/x-msdownload")}).status_code == 415


def test_report_pdf_and_share(client, user_headers, prop):
    r = client.post(f"/api/properties/{prop['id']}/reports", headers=user_headers).json()
    pdf = client.get(f"/api/reports/{r['id']}/pdf", headers=user_headers)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    tok = client.post(f"/api/reports/{r['id']}/share", headers=user_headers).json()["share_token"]
    s = client.get(f"/api/shared/{tok}").json()
    assert s["snapshot"]["property"]["id"] == prop["id"] and s["is_mock"]
    assert client.get(f"/api/shared/{tok}/pdf").content[:4] == b"%PDF"
    client.delete(f"/api/reports/{r['id']}/share", headers=user_headers)
    assert client.get(f"/api/shared/{tok}").status_code == 404


def test_watchlist_and_dashboard(client, user_headers, prop):
    assert client.post(f"/api/watchlist/{prop['id']}", headers=user_headers).json()["watching"]
    r = client.post(f"/api/watchlist/{prop['id']}/check", headers=user_headers).json()
    assert r["changed"] is False  # deterministic source: no change
    d = client.get("/api/dashboard", headers=user_headers).json()
    assert d["totals"]["watching"] == 1 and d["totals"]["reports"] >= 1 and d["recent"]


def test_identify_document_finds_parcel_without_storing(client, user_headers, prop):
    before = len(client.get("/api/documents", headers=user_headers).json())
    note = (f"RECORD OF RIGHTS\nVillage: {prop['village']}\nSurvey No: {prop['survey_no']}\nOwner: {prop['current_owner']}\n")
    r = client.post("/api/documents/identify", headers=user_headers, files={"file": ("rtc.txt", note.encode(), "text/plain")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["readable"] and d["fields"]["survey_no"] == prop["survey_no"]
    assert d["fields"].get("village", "").lower() == prop["village"].lower()
    assert any(m["id"] == prop["id"] for m in d["matches"])
    assert len(client.get("/api/documents", headers=user_headers).json()) == before


def test_identify_unreadable_and_rejected_types(client, user_headers):
    r = client.post("/api/documents/identify", headers=user_headers, files={"file": ("blank.txt", b"   ", "text/plain")}).json()
    assert r["readable"] is False and r["matches"] == [] and r["doc_type"] == "UNKNOWN"
    assert client.post("/api/documents/identify", headers=user_headers, files={"file": ("x.exe", b"MZ", "application/x-msdownload")}).status_code == 415
