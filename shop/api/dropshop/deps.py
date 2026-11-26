"""FastAPI dependencies."""

from collections.abc import Callable, Iterator
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from dropshop.models import Admin, ApiKey
from dropshop.services.api_keys import resolve_key
from dropshop.services.auth import resolve_admin

_bearer = HTTPBearer(auto_error=False)


def get_db(request: Request) -> Iterator[Session]:
    """One session per request, always closed afterwards."""
    db: Session = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


DbSession = Annotated[Session, Depends(get_db)]


def bearer_token(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str | None:
    return creds.credentials if creds is not None else None


def not_authenticated() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def current_admin(db: DbSession, token: Annotated[str | None, Depends(bearer_token)]) -> Admin:
    admin = resolve_admin(db, token) if token else None
    if admin is None:
        raise not_authenticated()
    return admin


CurrentAdmin = Annotated[Admin, Depends(current_admin)]
Token = Annotated[str | None, Depends(bearer_token)]


def integration_key(required: Literal["read", "read_write"]) -> Callable[..., ApiKey]:
    """Dependency factory: a live API key, with write scope when `required` says so.
    Admin session tokens are not API keys (and API keys are not admin tokens)."""

    def _check(db: DbSession, token: Token) -> ApiKey:
        key = resolve_key(db, token) if token else None
        if key is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if required == "read_write" and key.scope != "read_write":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This API key is read-only")
        db.commit()  # keep last_used_at
        return key

    return _check


ReadKey = Annotated[ApiKey, Depends(integration_key("read"))]
WriteKey = Annotated[ApiKey, Depends(integration_key("read_write"))]
