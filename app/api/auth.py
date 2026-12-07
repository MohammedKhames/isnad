"""Login + the `current_user` dependency that protects other endpoints."""
from __future__ import annotations

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import select

from app.core.security import create_access_token, decode_access_token, verify_password
from app.db import get_session
from app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")   # adds the "Authorize" button in /docs


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class Me(BaseModel):
    username: str
    tenant: str
    role: str
    clearance: int


@router.post("/token", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends()) -> Token:
    with get_session() as session:
        user = session.scalars(select(User).where(User.username == form.username)).first()
    # same message for "no such user" and "wrong password": don't tell attackers which one
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password",
                            headers={"WWW-Authenticate": "Bearer"})
    return Token(access_token=create_access_token(user.username, user.tenant, user.role))


def current_user(token: str = Depends(oauth2_scheme)) -> User:
    """Every protected endpoint gets the logged-in user from here — never from the request body."""
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                                 headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = decode_access_token(token)
    except jwt.InvalidTokenError:
        raise unauthorized from None
    with get_session() as session:
        user = session.scalars(select(User).where(User.username == claims.get("sub"))).first()
    if user is None:          # user deleted after the token was issued
        raise unauthorized
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can do this.")
    return user


@router.get("/me", response_model=Me)
def me(user: User = Depends(current_user)) -> Me:
    return Me(username=user.username, tenant=user.tenant, role=user.role, clearance=user.clearance)
