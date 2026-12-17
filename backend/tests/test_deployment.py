"""Deployment plumbing: health checks, production guards, security headers, JSON logs."""
import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest

from app.core import config
from app.core.logging import JsonFormatter

BACKEND = Path(__file__).resolve().parents[1]


def test_liveness_needs_no_database(client):
    r = client.get("/api/health/live")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_readiness_reports_database_and_version(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["database"] is True
    assert body["version"] and body["environment"] == "test"


def test_readiness_is_503_when_database_is_down(client, monkeypatch):
    from app.api import meta

    class Broken:
        def connect(self):
            raise ConnectionError("db down")

    monkeypatch.setattr(meta, "engine", Broken())
    r = client.get("/api/health")
    assert r.status_code == 503 and r.json()["status"] == "degraded"


def test_security_headers(client):
    h = client.get("/api/health/live").headers
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["X-Frame-Options"] == "DENY"


def _settings(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    config.get_settings.cache_clear()
    try:
        return config.get_settings()
    finally:
        config.get_settings.cache_clear()


def test_production_guards(monkeypatch):
    strong = "x" * 40
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET="short", COOKIE_SECURE="true")
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET=strong, COOKIE_SECURE="false")
    with pytest.raises(RuntimeError, match="CRON_SECRET"):
        _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET=strong, COOKIE_SECURE="true", CRON_SECRET="weak")
    s = _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET=strong, COOKIE_SECURE="true", CRON_SECRET="")
    assert s.sample_data is False  # samples stay off in production unless SAMPLE_DATA_ENABLED=true
    s = _settings(monkeypatch, ENVIRONMENT="production", JWT_SECRET=strong, COOKIE_SECURE="true", SAMPLE_DATA_ENABLED="true")
    assert s.sample_data is True


def test_json_log_lines():
    rec = logging.LogRecord("propertycheck", logging.WARNING, __file__, 1, "Hindi: %s", ("नमस्ते",), None)
    line = json.loads(JsonFormatter().format(rec))
    assert line["severity"] == "WARNING" and line["message"] == "Hindi: नमस्ते" and line["logger"] == "propertycheck"


def test_entrypoint_and_scripts_are_valid_shell():
    root = BACKEND.parent
    for script in (BACKEND / "docker-entrypoint.sh", root / "deploy/backup/backup.sh", root / "deploy/backup/restore.sh"):
        subprocess.run(["sh", "-n", str(script)], check=True)
    subprocess.run(["bash", "-n", str(root / "deploy/gcp-setup.sh")], check=True)


def test_hsts_only_with_secure_cookies(monkeypatch):
    # main.py reads settings at import; run in a fresh interpreter with production-like settings.
    code = (
        "from fastapi.testclient import TestClient; from app.main import app; "
        "print(TestClient(app).get('/api/health/live').headers.get('strict-transport-security'))"
    )
    env = {"ENVIRONMENT": "test", "COOKIE_SECURE": "true", "AI_ENABLED": "false", "PATH": "/usr/bin:/bin"}
    import os

    env["DATABASE_URL"] = os.environ["DATABASE_URL"]
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True, check=True)
    assert "max-age=31536000" in out.stdout
