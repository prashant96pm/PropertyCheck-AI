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


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    account_type: str = "individual"
    organization_name: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileIn(BaseModel):
    name: str | None = None
    preferred_language: str | None = None


def serialize_user(u: User) -> dict:
    org = u.organization
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "preferred_language": u.preferred_language,
            "organization": {"id": org.id, "name": org.name, "org_type": org.org_type, "plan": org.plan} if org else None,
            "created_at": u.created_at.isoformat()}


def _session_response(response: Response, user: User) -> dict:
    token = create_access_token(user.id, user.role, user.org_id)
    response.set_cookie(settings.cookie_name, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=settings.access_token_minutes * 60, path="/")
    return {"access_token": token, "token_type": "bearer", "user": serialize_user(user)}


@router.post("/register")
def register(body: RegisterIn, response: Response, request: Request, db: Session = Depends(get_db)):
    if body.account_type not in ORG_TYPES:
        raise HTTPException(400, f"account_type must be one of {ORG_TYPES}")
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "An account with this email already exists")
    org = None
    role = "user"
    if body.account_type != "individual":
        if not body.organization_name:
            raise HTTPException(400, "organization_name is required for business accounts")
        org = Organization(name=body.organization_name, org_type=body.account_type, plan="trial", monthly_quota=1000)
        db.add(org)
        db.flush()
        role = "org_admin"
    first_user = db.scalar(select(func.count(User.id))) == 0
    user = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password), role="admin" if first_user else role,
                org_id=org.id if org else None)
    db.add(user)
    db.commit()
    db.refresh(user)
    audit(db, "user.register", user.id, user.org_id, user.id, request.client.host if request.client else None, account_type=body.account_type)
    return _session_response(response, user)


@router.post("/login")
def login(body: LoginIn, response: Response, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(403, "Account disabled")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(db, "user.login", user.id, user.org_id, user.id, request.client.host if request.client else None)
    return _session_response(response, user)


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
