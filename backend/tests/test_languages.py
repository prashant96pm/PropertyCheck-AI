def test_preferred_language_codes(client, user_headers):
    for code in ("kn", "kok", "ta", "en"):
        r = client.patch("/api/auth/me", headers=user_headers, json={"preferred_language": code})
        assert r.status_code == 200 and r.json()["preferred_language"] == code
    assert client.patch("/api/auth/me", headers=user_headers, json={"preferred_language": "xx"}).status_code == 422


def test_state_languages_exposed(client, user_headers, prop):
    d = client.get(f"/api/properties/{prop['id']}", headers=user_headers).json()
    assert d["state_info"]["languages"][0] == "kn"
    cov = {s["state_code"]: s for s in client.get("/api/meta/coverage").json()["states"]}
    assert cov["GA"]["languages"][0] == "kok" and cov["WB"]["languages"][0] == "bn"
