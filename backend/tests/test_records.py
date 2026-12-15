def test_retrieve_is_deterministic_and_labelled(client, user_headers, prop):
    assert prop["is_mock"] is True and prop["data_source"] == "mock"
    assert prop["geometry"]["type"] == "Polygon"
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "KA", "district": "Bengaluru Urban", "village": "hebbal", "survey_no": "42/1"})
    assert r.json()["property"]["id"] == prop["id"]
    types = {x["record_type"] for x in r.json()["records"]}
    assert {"EC", "RTC", "KHATA", "SALE_DEED", "MUTATION", "SURVEY_SKETCH"} <= types
    assert all(x["is_mock"] and "SAMPLE DATA" in x["data"]["disclaimer"] for x in r.json()["records"])


def test_state_specific_record_names(client, user_headers):
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Maharashtra", "district": "Pune", "village": "Wagholi", "survey_no": "12"})
    names = {x["local_name"] for x in r.json()["records"]}
    assert "7/12 Utara" in names and "Property Card" in names
    recs = client.get(f"/api/properties/{r.json()['property']['id']}/records?types=ROR", headers=user_headers).json()["records"]
    assert len(recs) == 1 and recs[0]["record_type"] == "SATBARA"


def test_unsupported_state(client, user_headers):
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Atlantis", "district": "X1", "village": "Y1", "survey_no": "1"})
    assert r.status_code == 400


def test_search_filters_and_spatial(client, user_headers, prop):
    r = client.get("/api/properties/search", headers=user_headers, params={"state": "Karnataka", "survey_no": "42"}).json()
    assert any(p["id"] == prop["id"] for p in r["items"])
    owner = prop["current_owner"].split()[0]
    r = client.get("/api/properties/search", headers=user_headers, params={"owner": owner}).json()
    assert r["total"] >= 1
    lng, lat = prop["centroid"]
    r = client.get("/api/properties/search", headers=user_headers, params={"lat": lat, "lng": lng, "radius_m": 500}).json()
    assert r["items"][0]["id"] == prop["id"]
    fc = client.get("/api/properties/map", headers=user_headers, params={"bbox": f"{lng-0.01},{lat-0.01},{lng+0.01},{lat+0.01}"}).json()
    assert fc["type"] == "FeatureCollection" and fc["features"]


def test_title_chain_encumbrance_litigation(client, user_headers, prop):
    tc = client.get(f"/api/properties/{prop['id']}/title-chain", headers=user_headers).json()
    assert tc["total_transfers"] >= 3 and tc["is_mock"]
    assert tc["covered_from"] <= tc["window_start"][:4] + "-12-31" or not tc["covers_window"]
    assert "items" in client.get(f"/api/properties/{prop['id']}/encumbrances", headers=user_headers).json()
    assert "items" in client.get(f"/api/properties/{prop['id']}/litigation", headers=user_headers).json()


def test_coverage(client):
    cov = client.get("/api/meta/coverage").json()
    assert len(cov["states"]) >= 20
    assert all(s["live"] is False for s in cov["states"])  # no partner API configured in tests
