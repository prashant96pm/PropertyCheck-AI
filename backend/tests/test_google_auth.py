from fastapi.testclient import TestClient

from app.api import auth
from app.core.config import get_settings
from app.main import app


def test_google_sign_in(monkeypatch):
    c = TestClient(app)
    monkeypatch.setattr(auth.settings, "google_oauth_client_id", None)
    assert c.get("/api/auth/config").json() == {"google_client_id": None}
    assert c.post("/api/auth/google", json={"credential": "x" * 30}).status_code == 404

    monkeypatch.setattr(auth.settings, "google_oauth_client_id", "cid.apps.googleusercontent.com")
    tokens = {
        "good": {"iss": "https://accounts.google.com", "email": "Asha.Rao@gmail.com", "email_verified": True, "name": "Asha Rao"},
        "unverified": {"iss": "accounts.google.com", "email": "x@gmail.com", "email_verified": False},
    }

    def fake_verify(credential, client_id):
        assert client_id == "cid.apps.googleusercontent.com"
        key = credential.split(":")[0]
        if key not in tokens:
            raise ValueError("bad token")
        return tokens[key]

    monkeypatch.setattr(auth, "verify_google_credential", fake_verify)
    r = c.post("/api/auth/google", json={"credential": "good:" + "x" * 30})
    assert r.status_code == 200 and r.json()["created"] is True
    assert r.json()["user"]["email"] == "asha.rao@gmail.com" and r.json()["user"]["name"] == "Asha Rao"
    assert c.get("/api/auth/me").json()["email"] == "asha.rao@gmail.com"  # cookie session set

    r = c.post("/api/auth/google", json={"credential": "good:" + "x" * 30})
    assert r.json()["created"] is False
    # Google-only account has no password
    assert TestClient(app).post("/api/auth/login", json={"email": "asha.rao@gmail.com", "password": "anything123"}).status_code == 401
    assert c.post("/api/auth/google", json={"credential": "unverified:" + "x" * 30}).status_code == 401
    assert c.post("/api/auth/google", json={"credential": "forged:" + "x" * 30}).status_code == 401
