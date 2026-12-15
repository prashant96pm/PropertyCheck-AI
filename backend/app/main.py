"""PropertyCheck AI API."""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin, assistant, auth, dashboard, documents, meta, org, properties, public_v1, reports, watch
from app.core.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()

app = FastAPI(
    title="PropertyCheck AI API",
    version="3.0.0",
    description="Property intelligence for India: land records, title chain, risk and fraud scoring, AI assistant, reports and B2B APIs. "
                "Records marked is_mock=true are synthetic sample data, not government records.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logging.getLogger("propertycheck").exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


for r in (meta.router, auth.router, dashboard.router, properties.router, documents.router, reports.router, assistant.router, watch.router,
          org.router, admin.router, public_v1.router):
    app.include_router(r, prefix="/api")
