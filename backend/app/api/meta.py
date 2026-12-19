from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.ai import llm
from app.connectors.registry import connectors, coverage
from app.connectors.states import RECORD_TYPES
from app.db import engine

router = APIRouter(tags=["meta"])


@router.get("/health/live")
def live():
    """Liveness: the process is up. No database call, so a slow database never restarts the container."""
    return {"status": "ok"}


@router.get("/health")
def health():
    """Readiness: the database answers. Returns 503 when it does not, so load balancers and uptime checks notice."""
    from app.core.config import get_settings

    db_ok = True
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    s = get_settings()
    body = {"status": "ok" if db_ok else "degraded", "database": db_ok, "ai": llm.backend_name(),
            "version": s.app_version, "environment": s.environment}
    return JSONResponse(body, status_code=200 if db_ok else 503)


@router.get("/meta/site")
def site_info():
    """Operator details for the privacy policy, terms and contact pages. Missing values come back as null."""
    from app.core.config import get_settings

    s = get_settings()
    return {"operator": s.site_operator_name, "contact_email": s.site_contact_email, "grievance_officer": s.site_grievance_officer,
            "grievance_email": s.site_grievance_email or s.site_contact_email, "address": s.site_address, "jurisdiction": s.site_jurisdiction,
            "ai_enabled": llm.enabled(), "sample_data": s.sample_data, "google_sign_in": bool(s.google_oauth_client_id)}


@router.get("/meta/demo-logins")
def demo_logins():
    """One-click demo accounts for the sign-in page. The admin is offered only while it still uses the
    shared demo password, i.e. until ADMIN_PASSWORD is set."""
    from app.core.config import get_settings
    from app.seed import ADMIN_EMAIL, DEMO_DOMAIN

    s = get_settings()
    if not s.show_demo_logins or not s.sample_data:
        return {"show": False, "accounts": []}
    roles = ["buyer", "bank", "nbfc", "legal", "gov"] + ([] if s.admin_password else ["admin"])
    accounts = [{"role": r, "email": ADMIN_EMAIL if r == "admin" else r + DEMO_DOMAIN} for r in roles]
    return {"show": True, "password": s.demo_password, "accounts": accounts}


@router.get("/meta/coverage")
def get_coverage():
    return {"states": coverage(), "connectors": [c.status() for c in connectors()]}


@router.get("/meta/record-types")
def record_types():
    return RECORD_TYPES


@router.get("/meta/ai")
def ai_status():
    from app.core.config import get_settings

    return {"backend": llm.backend_name(), "model": get_settings().gemini_model if llm.enabled() else None}
