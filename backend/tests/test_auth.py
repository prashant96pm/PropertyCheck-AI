from tests.conftest import register


def test_register_login_me(client, admin_headers):
    h = register(client, "alice@test.dev")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["email"] == "alice@test.dev" and me["role"] == "user"
    r = client.post("/api/auth/login", json={"email": "alice@test.dev", "password": "Password123!"})
    assert r.status_code == 200 and "pc_session" in r.cookies


def test_bad_login_and_duplicate(client, admin_headers):
    assert client.post("/api/auth/login", json={"email": "alice@test.dev", "password": "wrong-pass"}).status_code == 401
    r = client.post("/api/auth/register", json={"name": "X Y", "email": "alice@test.dev", "password": "Password123!"})
    assert r.status_code == 409


def test_first_user_is_admin_and_business_account(client, admin_headers, bank_headers):
    assert client.get("/api/auth/me", headers=admin_headers).json()["role"] == "admin"
    me = client.get("/api/auth/me", headers=bank_headers).json()
    assert me["role"] == "org_admin" and me["organization"]["org_type"] == "bank"


def test_requires_auth():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/api/dashboard").status_code == 401
