from collections import defaultdict, deque
from datetime import datetime, timezone
import time

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token, hash_api_key
from app.db import get_db
from app.models import ApiKey, ApiUsage, Organization, User

settings = get_settings()


def _token_from_request(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(settings.cookie_name)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _token_from_request(request)
    payload = decode_access_token(token) if token else None
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user = db.get(User, payload["sub"])
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    try:
        return get_current_user(request, db)
    except HTTPException:
        return None


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return user

    return checker


require_admin = require_roles("admin")


def require_org_user(user: User = Depends(get_current_user)) -> User:
    if not user.org_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This feature requires an organisation account")
    return user


def require_org_admin(user: User = Depends(require_org_user)) -> User:
    if user.role not in ("org_admin", "admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Organisation admin role required")
    return user


# ---- Public API (API key) -------------------------------------------------
_rate_windows: dict[str, deque] = defaultdict(deque)


class ApiClient:
    def __init__(self, key: ApiKey, org: Organization):
        self.key = key
        self.org = org


def get_api_client(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> ApiClient:
    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-API-Key header")
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(x_api_key)))
    if not key or key.revoked_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or revoked API key")
    window = _rate_windows[key.id]
    now = time.monotonic()
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= settings.public_api_rate_per_minute:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Rate limit exceeded", headers={"Retry-After": "60"})
    window.append(now)
    key.last_used_at = datetime.now(timezone.utc)
    db.add(ApiUsage(org_id=key.org_id, api_key_id=key.id, endpoint=request.url.path, status_code=200))
    db.commit()
    org = db.get(Organization, key.org_id)
    return ApiClient(key, org)


def require_scope(scope: str):
    def checker(client: ApiClient = Depends(get_api_client)) -> ApiClient:
        if scope not in (client.key.scopes or []) and "*" not in (client.key.scopes or []):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"API key lacks scope '{scope}'")
        return client

    return checker
