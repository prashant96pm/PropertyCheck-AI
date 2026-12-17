"""Download-my-data and delete-my-account, plus the public site details endpoint."""
import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog, Conversation, User
from tests.conftest import register

# The first account registered becomes platform admin; make sure that is the shared admin fixture.
pytestmark = pytest.mark.usefixtures("admin_headers")


def test_site_info_is_public(client):
    r = client.get("/api/meta/site")
    assert r.status_code == 200
    body = r.json()
    assert {"operator", "contact_email", "grievance_officer", "grievance_email", "address", "jurisdiction"} <= body.keys()


def test_export_contains_my_data(client):
    h = register(client, "export-me@test.dev")
    c = client.post("/api/assistant/conversations", headers=h, json={}).json()
    client.post(f"/api/assistant/conversations/{c['id']}/messages", headers=h, json={"content": "Remember that my budget is 80 lakh"})
    r = client.get("/api/account/export", headers=h)
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["profile"]["email"] == "export-me@test.dev"
    assert data["profile"]["signed_in_with"] == "password"
    assert any("80 lakh" in m["content"] for conv in data["conversations"] for m in conv["messages"])
    assert "password_hash" not in r.text


def test_delete_needs_the_password(client):
    h = register(client, "keep-me@test.dev")
    r = client.request("DELETE", "/api/account", headers=h, json={"confirm": "wrong-password"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "confirm_failed"
    assert client.get("/api/auth/me", headers=h).status_code == 200


def test_delete_removes_account_and_personal_data(client):
    h = register(client, "delete-me@test.dev")
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    client.post("/api/assistant/conversations", headers=h, json={})
    r = client.request("DELETE", "/api/account", headers=h, json={"confirm": "Password123!"})
    assert r.status_code == 200, r.text
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.post("/api/auth/login", json={"email": "delete-me@test.dev", "password": "Password123!"}).status_code == 401
    with SessionLocal() as db:
        assert db.get(User, uid) is None
        assert not db.scalars(select(Conversation).where(Conversation.user_id == uid)).all()
        logs = db.scalars(select(AuditLog).where(AuditLog.actor_id == uid)).all()
        assert all(l.ip is None for l in logs)
        assert db.scalar(select(AuditLog).where(AuditLog.action == "account.deleted", AuditLog.target == uid)) is not None
    # The email can be used again for a fresh account.
    register(client, "delete-me@test.dev")


def test_last_org_admin_must_hand_over_first(client):
    h = register(client, "orgboss@test.dev", account_type="bank", org="Delete Test Bank")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["role"] == "org_admin"
    r = client.post("/api/org/members", headers=h, json={"name": "Analyst", "email": "analyst-del@test.dev", "password": "Password123!", "role": "analyst"})
    assert r.status_code in (200, 201), r.text
    r = client.request("DELETE", "/api/account", headers=h, json={"confirm": "Password123!"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "last_org_admin"


def test_last_platform_admin_cannot_delete(client, admin_headers):
    r = client.request("DELETE", "/api/account", headers=admin_headers, json={"confirm": "Password123!"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "last_platform_admin"
