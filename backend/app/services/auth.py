"""Login, sessions, and logout.

Bearer tokens are opaque random strings; only their SHA-256 is stored, so a
database leak does not leak usable sessions, and logout is a real revocation.
"""

import threading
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
    """Login attempts for this account or client address exceeded the window limit."""


class LoginBusy(Exception):
    """Every password-check slot stayed taken for the whole wait."""


# One argon2 check costs ~64 MB and ~0.1 s of CPU. Capping how many run at once stops a
# flood of logins (with made-up emails) from exhausting memory or CPU.
PASSWORD_CHECK_SLOTS = 2
PASSWORD_CHECK_WAIT_SECONDS = 10.0
_password_slots = threading.BoundedSemaphore(PASSWORD_CHECK_SLOTS)


def check_password(
    password: str, password_hash: str, *, wait_seconds: float = PASSWORD_CHECK_WAIT_SECONDS
) -> bool:
    """verify_password, but at most PASSWORD_CHECK_SLOTS at once. Raises LoginBusy."""
    if not _password_slots.acquire(timeout=wait_seconds):
        raise LoginBusy
    try:
        return verify_password(password, password_hash)
    finally:
        _password_slots.release()


def authenticate(
    db: Session,
    *,
    email: str,
    password: str,
    limiter: RateLimiter,
    max_attempts: int,
    request_id: str | None,
    client_ip: str | None = None,
    max_ip_attempts: int | None = None,
) -> User:
    """Check credentials.

    Raises InvalidCredentials, TooManyAttempts, LoginBusy, or RateLimiterUnavailable.

    Attempts are counted *before* the password is checked, so once a limit is hit even
    the correct password is refused until the window ends. Two counters: per account
    (stops guessing one password) and per client address (stops rotating emails).
    """
    if client_ip is not None and max_ip_attempts is not None:
        # Never reset on success: one valid account must not clear the address's budget.
        if limiter.hit(f"login-ip:{client_ip}") > max_ip_attempts:
            raise TooManyAttempts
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
    password_ok = check_password(
        password, user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    )
    if user is None or not password_ok or not user.is_active:
        # Unknown emails are attacker-chosen text: record that it happened, not the text.
        details = {"email": normalized} if user is not None else {"account": "unknown"}
        record_audit(
            db,
            action="auth.login_failed",
            actor_user_id=None,
            request_id=request_id,
            details=details,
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
