"""PropertyCheck AI API."""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import account, admin, assistant, auth, dashboard, documents, meta, official_copies, org, properties, public_v1, reports, watch
from app.core.config import get_settings

settings = get_settings()  # also sets up logging (LOG_FORMAT)

app = FastAPI(
    title="PropertyCheck AI API",
    description="Property intelligence for India: land records, title chain, risk and fraud scoring, AI assistant, reports and B2B APIs. "
                "Records marked is_mock=true are synthetic sample data, not government records.",
    version=settings.app_version,
    docs_url="/api/docs" if settings.api_docs_enabled else None,
    openapi_url="/api/openapi.json" if settings.api_docs_enabled else None,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.cookie_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logging.getLogger("propertycheck").exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


for r in (meta.router, auth.router, account.router, dashboard.router, properties.router, documents.router, reports.router, assistant.router, watch.router,
          org.router, admin.router, official_copies.router, public_v1.router):
    app.include_router(r, prefix="/api")
