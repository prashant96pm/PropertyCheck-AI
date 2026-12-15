from fastapi import APIRouter
from sqlalchemy import text

from app.ai import llm
from app.connectors.registry import connectors, coverage
from app.connectors.states import RECORD_TYPES
from app.db import engine

router = APIRouter(tags=["meta"])


@router.get("/health")
def health():
    db_ok = True
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "ai": llm.backend_name()}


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
