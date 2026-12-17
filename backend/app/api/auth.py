from typing import Literal
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db import get_db
from app.models import ORG_TYPES, Organization, User
from app.services.audit import audit

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


LangCode = Literal["en", "hi", "bn", "mr", "te", "ta", "gu", "kn", "ml", "or", "pa", "as", "kok"]


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    account_type: str = "individual"
    organization_name: str | None = None
    preferred_language: LangCode | None = None  # the language picked on the sign-up page


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class GoogleIn(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)
    account_type: str = "individual"
    organization_name: str | None = None
    preferred_language: LangCode | None = None


class ProfileIn(BaseModel):
    name: str | None = None
    preferred_language: LangCode | None = None


def serialize_user(u: User) -> dict:
    org = u.organization
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "preferred_language": u.preferred_language, "has_password": bool(u.password_hash),
            "organization": {"id": org.id, "name": org.name, "org_type": org.org_type, "plan": org.plan} if org else None,
            "created_at": u.created_at.isoformat()}


def _session_response(response: Response, user: User) -> dict:
    token = create_access_token(user.id, user.role, user.org_id)
    response.set_cookie(settings.cookie_name, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=settings.access_token_minutes * 60, path="/")
    return {"access_token": token, "token_type": "bearer", "user": serialize_user(user)}


def _create_user(db: Session, name: str, email: str, password_hash: str | None, account_type: str, organization_name: str | None,
                 language: str | None = None) -> User:
    if account_type not in ORG_TYPES:
        raise HTTPException(400, f"account_type must be one of {ORG_TYPES}")
    org = None
    role = "user"
    if account_type != "individual":
        if not organization_name:
            raise HTTPException(400, "organization_name is required for business accounts")
        org = Organization(name=organization_name, org_type=account_type, plan="trial", monthly_quota=1000)
        db.add(org)
        db.flush()
        role = "org_admin"
    admins = {e.strip().lower() for e in settings.bootstrap_admin_emails.split(",") if e.strip()}
    first_user = settings.environment != "production" and db.scalar(select(func.count(User.id))) == 0
    make_admin = first_user or email.lower() in admins
    user = User(name=name, email=email.lower(), password_hash=password_hash, role="admin" if make_admin else role, org_id=org.id if org else None,
                preferred_language=language or "en")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/register")
def register(body: RegisterIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    user = _create_user(db, body.name, body.email, hash_password(body.password), body.account_type, body.organization_name, body.preferred_language)
    audit(db, "user.register", user.id, user.org_id, user.id, request.client.host if request.client else None, account_type=body.account_type)
    return _session_response(response, user)


_failed_logins: dict[str, deque] = defaultdict(deque)


def _throttle_key(request: Request, email: str) -> str:
    return f"{request.client.host if request.client else '-'}|{email.lower()}"


@router.post("/login")
def login(body: LoginIn, response: Response, request: Request, db: Session = Depends(get_db)):
    key = _throttle_key(request, body.email)
    window = _failed_logins[key]
    now = time.monotonic()
    while window and now - window[0] > 900:
        window.popleft()
    if len(window) >= settings.login_attempts_per_15min:
        raise HTTPException(429, "Too many failed sign-in attempts. Try again in 15 minutes.", headers={"Retry-After": "900"})
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        window.append(now)
        raise HTTPException(401, "Invalid email or password")
    _failed_logins.pop(key, None)
    if not user.is_active:
        raise HTTPException(403, "Account disabled")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, "user.login", user.id, user.org_id, user.id, request.client.host if request.client else None)
    return _session_response(response, user)


def verify_google_credential(credential: str, client_id: str) -> dict:
    """Verify a Google Identity Services ID token (signature, expiry, audience, issuer)."""
    from google.auth.transport import requests as g_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credential, g_requests.Request(), client_id)


@router.get("/config")
def auth_config():
    return {"google_client_id": settings.google_oauth_client_id}


@router.post("/google")
def google_sign_in(body: GoogleIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if not settings.google_oauth_client_id:
        raise HTTPException(404, "Google sign-in is not enabled")
    try:
        info = verify_google_credential(body.credential, settings.google_oauth_client_id)
    except ValueError:
        raise HTTPException(401, "Google sign-in could not be verified")
    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com") or not info.get("email") or not info.get("email_verified"):
        raise HTTPException(401, "Google account email is not verified")
    email = info["email"].lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    created = user is None
    if created:
        user = _create_user(db, info.get("name") or email.split("@")[0], email, None, body.account_type, body.organization_name, body.preferred_language)
    if not user.is_active:
        raise HTTPException(403, "Account disabled")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, "user.register" if created else "user.login", user.id, user.org_id, user.id, request.client.host if request.client else None, method="google")
    return {**_session_response(response, user), "created": created}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(settings.cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return serialize_user(user)


@router.patch("/me")
def update_me(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.name:
        user.name = body.name
    if body.preferred_language:
        user.preferred_language = body.preferred_language
    db.commit()
    return serialize_user(user)
