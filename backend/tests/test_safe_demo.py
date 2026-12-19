"""Sharing a demo link: no forgeable sessions, admin kept off the sign-in page, shared accounts protected, AI capped."""
import pytest
from sqlalchemy import select

from app.ai import llm
from app.core.config import KNOWN_WEAK_JWT_SECRETS, _local_jwt_secret, get_settings
from app.core.security import hash_password, verify_password
from app.db import SessionLocal
from app.models import User
from app.seed import ADMIN_EMAIL, sync_demo_passwords


@pytest.fixture
def demo_users():
    db = SessionLocal()
    emails = [ADMIN_EMAIL, "buyer@propertycheck.demo"]
    for e in emails:
        if not db.scalar(select(User).where(User.email == e)):
            db.add(User(name="Demo", email=e, role="admin" if e == ADMIN_EMAIL else "user", password_hash=hash_password("Demo@12345")))
    db.commit()
    yield db
    db.close()


def test_weak_jwt_secret_is_replaced_and_kept(tmp_path):
    s = get_settings()
    assert s.jwt_secret not in KNOWN_WEAK_JWT_SECRETS and len(s.jwt_secret) >= 32
    a = _local_jwt_secret(tmp_path)
    assert len(a) >= 32 and _local_jwt_secret(tmp_path) == a
    assert not list(tmp_path.glob(".jwt_secret.*"))  # no temp files left behind


def test_demo_logins_hide_admin_once_admin_password_is_set(client, monkeypatch):
    s = get_settings()
    d = client.get("/api/meta/demo-logins").json()
    assert d["show"] and ADMIN_EMAIL in [a["email"] for a in d["accounts"]]
    monkeypatch.setattr(s, "admin_password", "A-strong-admin-pass-123")
    d = client.get("/api/meta/demo-logins").json()
    assert d["show"] and ADMIN_EMAIL not in [a["email"] for a in d["accounts"]] and len(d["accounts"]) == 5
    monkeypatch.setattr(s, "show_demo_logins", False)
    assert client.get("/api/meta/demo-logins").json() == {"show": False, "accounts": []}


def test_admin_password_applies_to_existing_database(client, demo_users, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "admin_password", "A-strong-admin-pass-123")
    assert sync_demo_passwords(demo_users) == 1
    assert client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "Demo@12345"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": "A-strong-admin-pass-123"}).status_code == 200
    # The other demo accounts keep the demo password unless DEMO_PASSWORD is set.
    buyer = demo_users.scalar(select(User).where(User.email == "buyer@propertycheck.demo"))
    assert verify_password("Demo@12345", buyer.password_hash)
    assert sync_demo_passwords(demo_users) == 0  # nothing to do the second time


def test_shared_demo_account_cannot_be_deleted(client, demo_users):
    r = client.post("/api/auth/login", json={"email": "buyer@propertycheck.demo", "password": "Demo@12345"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.request("DELETE", "/api/account", headers=h, json={"confirm": "Demo@12345"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "demo_account"


def test_ai_daily_call_limit(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_daily_call_limit", 2)
    monkeypatch.setitem(llm._calls, "day", "")
    assert [llm._within_daily_limit() for _ in range(3)] == [True, True, False]
    monkeypatch.setattr(get_settings(), "ai_daily_call_limit", 0)
    assert llm._within_daily_limit()
