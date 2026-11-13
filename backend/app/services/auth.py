"""Login, sessions, and logout.

Bearer tokens are opaque random strings; only their SHA-256 is stored, so a
database leak does not leak usable sessions, and logout is a real revocation.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import DUMMY_PASSWORD_HASH, hash_token, new_session_token, verify_password
from app.models import AuthSession, User
from app.services.audit import record_audit
from app.services.rate_limit import RateLimiter
from app.services.users import normalize_email


class InvalidCredentials(Exception):
    """Unknown email, wrong password, or inactive account — deliberately indistinguishable."""


class TooManyAttempts(Exception):
    """Login attempts for this account exceeded the window limit."""


def authenticate(
    db: Session,
    *,
    email: str,
    password: str,
    limiter: RateLimiter,
    max_attempts: int,
    request_id: str | None,
) -> User:
    """Check credentials. Raises InvalidCredentials, TooManyAttempts, or RateLimiterUnavailable.

    The attempt is counted *before* the password is checked, so once the limit is hit
    even the correct password is refused until the window ends.
    """
    normalized = normalize_email(email)
    key = f"login:{normalized}"
    attempts = limiter.hit(key)  # RateLimiterUnavailable propagates: fail closed
    if attempts > max_attempts:
        # Audit only the first blocked attempt per window: unauthenticated callers must not
        # be able to grow the audit table without bound by hammering a locked account.
        if attempts == max_attempts + 1:
            record_audit(
                db,
                action="auth.login_rate_limited",
                actor_user_id=None,
                request_id=request_id,
                details={"email": normalized},
            )
            db.commit()
        raise TooManyAttempts

    user = db.scalars(select(User).where(User.email == normalized)).one_or_none()
    # Always run one argon2 verification so timing does not reveal whether the account exists.
    password_ok = verify_password(
        password, user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    )
    if user is None or not password_ok or not user.is_active:
        record_audit(
            db,
            action="auth.login_failed",
            actor_user_id=None,
            request_id=request_id,
            details={"email": normalized},
        )
        db.commit()
        raise InvalidCredentials

    limiter.reset(key)
    record_audit(db, action="auth.login_succeeded", actor_user_id=user.id, request_id=request_id)
    return user


def create_session(db: Session, user: User, ttl: timedelta) -> tuple[str, datetime]:
    """Create a session; return (raw_token, expires_at). The raw token is never stored."""
    raw_token = new_session_token()
    expires_at = datetime.now(UTC) + ttl
    db.add(AuthSession(user_id=user.id, token_hash=hash_token(raw_token), expires_at=expires_at))
    db.flush()
    return raw_token, expires_at


def _active_session(db: Session, raw_token: str) -> AuthSession | None:
    return db.scalars(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(raw_token),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > datetime.now(UTC),
        )
    ).one_or_none()


def resolve_session(db: Session, raw_token: str) -> User | None:
    """The active user behind a valid, unexpired, unrevoked token — else None."""
    session = _active_session(db, raw_token)
    if session is None:
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    return user


def revoke_session(db: Session, raw_token: str) -> None:
    session = _active_session(db, raw_token)
    if session is not None:
        session.revoked_at = datetime.now(UTC)
        db.flush()
