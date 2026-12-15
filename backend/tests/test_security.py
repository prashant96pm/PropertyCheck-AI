import pytest

from app.services.webhooks import UnsafeWebhookUrl, validate_webhook_url


@pytest.mark.parametrize("url", ["http://example.com/hook", "https://127.0.0.1/x", "https://169.254.169.254/computeMetadata/v1/", "https://10.0.0.5/x", "https://localhost/x"])
def test_webhook_ssrf_blocked(url):
    with pytest.raises(UnsafeWebhookUrl):
        validate_webhook_url(url)


def test_webhook_api_rejects_private(client, bank_headers):
    r = client.post("/api/org/webhooks", headers=bank_headers, json={"url": "https://169.254.169.254/latest"})
    assert r.status_code == 400


def test_login_throttle(client, admin_headers):
    from tests.conftest import register

    register(client, "throttle@test.dev")
    for _ in range(10):
        assert client.post("/api/auth/login", json={"email": "throttle@test.dev", "password": "wrong-password"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "throttle@test.dev", "password": "Password123!"})
    assert r.status_code == 429


def test_production_requires_strong_secret(monkeypatch):
    from app.core import config

    config.get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET", "short")
    try:
        with pytest.raises(RuntimeError):
            config.get_settings()
    finally:
        monkeypatch.setenv("ENVIRONMENT", "test")
        config.get_settings.cache_clear()


def test_memory_rejects_unknown_property(client, user_headers):
    r = client.post("/api/assistant/memory", headers=user_headers, json={"fact": "x fact", "property_id": "prop_nope"})
    assert r.status_code == 404
