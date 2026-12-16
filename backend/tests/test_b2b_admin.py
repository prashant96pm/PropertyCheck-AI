import time


def test_org_cases_and_dashboard(client, bank_headers, prop):
    c = client.post("/api/org/cases", headers=bank_headers, json={"property_id": prop["id"], "applicant_name": "Borrower One", "amount_inr": 4500000}).json()
    assert c["kind"] == "loan" and c["risk_grade"] and c["reference"].startswith("BAN-")
    u = client.patch(f"/api/org/cases/{c['id']}", headers=bank_headers, json={"status": "approved"}).json()
    assert u["status"] == "approved"
    d = client.get("/api/org/dashboard", headers=bank_headers).json()
    assert d["totals"]["cases"] == 1 and d["case_kind"] == "loan"


def test_individual_cannot_use_org(client, user_headers):
    assert client.get("/api/org/dashboard", headers=user_headers).status_code == 403


def test_api_key_public_api_and_bulk(client, bank_headers):
    k = client.post("/api/org/api-keys", headers=bank_headers, json={"name": "core-banking", "scopes": ["records:read", "risk:read", "verify:write", "bulk:write"]}).json()
    h = {"X-API-Key": k["key"]}
    body = {"state": "Tamil Nadu", "district": "Chennai", "village": "Sholinganallur", "survey_no": "77/2"}
    r = client.post("/api/v1/records/retrieve", headers=h, json=body)
    assert r.status_code == 200 and r.json()["property"]["is_mock"]
    assert "Patta / Chitta" in {x["local_name"] for x in r.json()["records"]}
    assert client.post("/api/v1/risk", headers=h, json=body).json()["grade"]
    v = client.post("/api/v1/verify-owner", headers=h, json={**body, "claimed_owner": r.json()["property"]["current_owner"]}).json()
    assert v["result"] in ("MATCH", "PARTIAL")
    assert client.post("/api/v1/reports", headers=h, json=body).status_code == 403  # scope not granted
    assert client.post("/api/v1/risk", headers={"X-API-Key": "pc_test_bogus"}, json=body).status_code == 401
    j = client.post("/api/v1/bulk", headers=h, json={"parcels": [body, {**body, "survey_no": "78/1"}, {"state": "Nowhere", "district": "a", "village": "b", "survey_no": "1"}]}).json()
    for _ in range(50):
        s = client.get(f"/api/v1/bulk/{j['job_id']}", headers=h).json()
        if s["status"] == "completed":
            break
        time.sleep(0.1)
    assert s["status"] == "completed" and s["processed"] == 3 and s["failed"] == 1
    client.delete(f"/api/org/api-keys/{k['id']}", headers=bank_headers)
    assert client.post("/api/v1/risk", headers=h, json=body).status_code == 401


def test_bulk_csv_upload(client, bank_headers):
    csv = "state,district,village,survey_no,claimed_owner,reference\nKarnataka,Mysuru,Hootagalli,12/3,Someone,LN-1\nGujarat,Surat,Vesu,8,,LN-2\n"
    j = client.post("/api/org/bulk", headers=bank_headers, files={"file": ("b.csv", csv.encode(), "text/csv")}).json()
    for _ in range(50):
        s = client.get(f"/api/org/bulk/{j['id']}", headers=bank_headers).json()
        if s["status"] == "completed":
            break
        time.sleep(0.1)
    assert s["processed"] == 2 and s["failed"] == 0 and s["results"][0]["ownership"]
    out = client.get(f"/api/org/bulk/{j['id']}/results.csv", headers=bank_headers).text
    assert out.startswith("row,reference,status") and "LN-2" in out
    bad = client.post("/api/org/bulk", headers=bank_headers, files={"file": ("b.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert bad.status_code == 400


def test_admin(client, admin_headers, user_headers):
    assert client.get("/api/admin/stats", headers=user_headers).status_code == 403
    s = client.get("/api/admin/stats", headers=admin_headers).json()
    assert s["users"] >= 3 and s["properties"] >= 1
    users = client.get("/api/admin/users", headers=admin_headers).json()
    target = next(u for u in users if u["email"] == "alice@test.dev")
    assert client.patch(f"/api/admin/users/{target['id']}", headers=admin_headers, json={"role": "analyst"}).json()["role"] == "analyst"
    assert any(a["action"] == "user.register" for a in client.get("/api/admin/audit", headers=admin_headers).json())


def test_admin_usage_and_export(client, admin_headers, user_headers, bank_headers, prop):
    assert client.get("/api/admin/usage", headers=user_headers).status_code == 403
    assert client.get("/api/admin/users.csv", headers=bank_headers).status_code == 403
    client.post(f"/api/properties/{prop['id']}/reports", headers=user_headers)
    u = client.get("/api/admin/usage?days=7", headers=admin_headers).json()
    assert u["days"] == 7 and len(u["daily"]) == 7 and u["daily"][-1]["date"]
    assert u["totals"]["reports"] >= 1 and u["totals"]["lookups"] >= 1
    assert u["active_users"]["total"] >= 3 and sum(u["languages"].values()) == u["active_users"]["total"]
    assert u["top_users"] and all(set(t) >= {"name", "email", "lookups", "reports"} for t in u["top_users"])
    assert u["organizations"] and all(o["used"] == o["api_calls"] + o["lookups"] for o in u["organizations"])
    assert any(o["api_calls"] > 0 and o["pct"] is not None for o in u["organizations"])  # the bank's public-API calls above
    assert client.get("/api/admin/usage?days=0", headers=admin_headers).status_code == 422

    users = client.get("/api/admin/users", headers=admin_headers).json()
    assert all("usage_30d" in x and "preferred_language" in x for x in users)

    r = client.get("/api/admin/users.csv", headers=admin_headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    header, *rows = r.text.strip().splitlines()
    assert header.startswith("name,email,role,organisation,language") and "reports_30d" in header and len(rows) == len(users)


def test_csv_formula_guard():
    from app.api.admin import _csv_safe
    assert _csv_safe("=HYPERLINK(1)") == "'=HYPERLINK(1)" and _csv_safe("Anita") == "Anita" and _csv_safe("") == ""
