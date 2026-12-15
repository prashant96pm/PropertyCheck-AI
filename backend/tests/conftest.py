import os

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://pc:pc@localhost:5432/propertycheck_test")
os.environ["AI_ENABLED"] = "false"
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402,F401
from app.db import Base, engine, ensure_extensions  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    ensure_extensions()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


def register(client, email, account_type="individual", org=None):
    r = client.post("/api/auth/register", json={"name": "Test User", "email": email, "password": "Password123!", "account_type": account_type, "organization_name": org})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_headers(client):
    return register(client, "first-admin@test.dev")  # first user becomes platform admin


@pytest.fixture(scope="session")
def user_headers(client, admin_headers):
    return register(client, "buyer@test.dev")


@pytest.fixture(scope="session")
def bank_headers(client, admin_headers):
    return register(client, "bank@test.dev", "bank", "Test Bank")


@pytest.fixture(scope="session")
def prop(client, user_headers):
    r = client.post("/api/properties/retrieve", headers=user_headers, json={"state": "Karnataka", "district": "Bengaluru Urban", "village": "Hebbal", "survey_no": "42/1"})
    assert r.status_code == 200, r.text
    return r.json()["property"]
