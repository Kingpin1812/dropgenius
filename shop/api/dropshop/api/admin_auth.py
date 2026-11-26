"""Admin login, logout, and who-am-I."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from dropshop.deps import CurrentAdmin, DbSession, Token
from dropshop.services import auth

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class TokenOut(BaseModel):
    token: str
    expires_at: datetime


class MeOut(BaseModel):
    email: str


@router.post("/login")
def login(body: LoginIn, request: Request, db: DbSession) -> TokenOut:
    try:
        token, expires_at = auth.login(
            db,
            body.email,
            body.password,
            hours=request.app.state.settings.admin_session_hours,
            limiter=request.app.state.login_limiter,
        )
    except auth.TooManyAttempts:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Wait 15 minutes."
        ) from None
    except auth.InvalidCredentials:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password") from None
    db.commit()
    return TokenOut(token=token, expires_at=expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(admin: CurrentAdmin, token: Token, db: DbSession) -> Response:
    if token:
        auth.logout(db, token)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
def me(admin: CurrentAdmin) -> MeOut:
    return MeOut(email=admin.email)
