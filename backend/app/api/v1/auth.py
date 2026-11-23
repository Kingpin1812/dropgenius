"""/api/v1/auth — login, logout, current user."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.deps import CurrentUser, DbSession, get_bearer_token, get_rate_limiter
from app.schemas.auth import LoginRequest, LoginResponse, UserOut
from app.services import auth as auth_service
from app.services.audit import record_audit
from app.services.rate_limit import RateLimiter, RateLimiterUnavailable

router = APIRouter(prefix="/auth", tags=["auth"])


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    db: DbSession,
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> LoginResponse:
    settings = request.app.state.settings
    try:
        user = auth_service.authenticate(
            db,
            email=body.email,
            password=body.password,
            limiter=limiter,
            max_attempts=settings.login_max_attempts,
            request_id=_request_id(request),
            client_ip=request.client.host if request.client else "unknown",  # never skip the limit
            max_ip_attempts=settings.login_max_attempts_per_ip,
        )
    except auth_service.LoginBusy:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Login temporarily busy. Try again shortly.",
            headers={"Retry-After": "5"},
        ) from None
    except auth_service.TooManyAttempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again later.",
            headers={"Retry-After": str(settings.login_window_seconds)},
        ) from None
    except auth_service.InvalidCredentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        ) from None
    except RateLimiterUnavailable:
        # Fail closed: without the attempt counter we cannot protect against brute force.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Login temporarily unavailable",
        ) from None

    token, expires_at = auth_service.create_session(
        db, user, timedelta(hours=settings.session_ttl_hours)
    )
    db.commit()
    return LoginResponse(
        access_token=token, expires_at=expires_at, user=UserOut.model_validate(user)
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    token: Annotated[str | None, Depends(get_bearer_token)],
) -> Response:
    if token:
        auth_service.revoke_session(db, token)
    record_audit(db, action="auth.logout", actor_user_id=user.id, request_id=_request_id(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
