"""Admin accounts, login sessions, and the login rate limit. Callers commit."""

import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from dropshop.models import Admin, AdminSession
from dropshop.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    hash_token,
    new_token,
    verify_password,
)

MIN_PASSWORD = 12
LOGIN_LIMIT = 10
LOGIN_WINDOW_SECONDS = 15 * 60


class InvalidCredentials(Exception):
    """Unknown email or wrong password: deliberately indistinguishable."""


class TooManyAttempts(Exception):
    pass


class AdminExists(Exception):
    pass


class LoginLimiter:
    """At most LOGIN_LIMIT login attempts per email per window (in memory: one process)."""

    def __init__(self, limit: int = LOGIN_LIMIT, window: float = LOGIN_WINDOW_SECONDS) -> None:
        self._limit, self._window = limit, window
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            attempts = self._attempts.setdefault(key, deque())
            while attempts and now - attempts[0] > self._window:
                attempts.popleft()
            if len(attempts) >= self._limit:
                return False
            attempts.append(now)
            return True


def normalize_email(email: str) -> str:
    return email.strip().lower()


def create_admin(db: Session, email: str, password: str) -> Admin:
    """Raises AdminExists (case-insensitive) or ValueError for a short password."""
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Use at least {MIN_PASSWORD} characters")
    address = normalize_email(email)
    if db.scalars(select(Admin.id).where(Admin.email == address)).first() is not None:
        raise AdminExists
    admin = Admin(email=address, password_hash=hash_password(password))
    db.add(admin)
    db.flush()
    return admin


def login(
    db: Session, email: str, password: str, *, hours: int, limiter: LoginLimiter
) -> tuple[str, datetime]:
    """A new session token (shown once) and its expiry."""
    address = normalize_email(email)
    if not limiter.allow(address):
        raise TooManyAttempts
    admin = db.scalars(select(Admin).where(Admin.email == address)).first()
    # Verify against a dummy hash for unknown emails: same cost, nothing revealed.
    valid = verify_password(password, admin.password_hash if admin else DUMMY_PASSWORD_HASH)
    if admin is None or not valid:
        raise InvalidCredentials
    token = new_token()
    expires_at = datetime.now(UTC) + timedelta(hours=hours)
    db.add(AdminSession(admin_id=admin.id, token_hash=hash_token(token), expires_at=expires_at))
    db.flush()
    return token, expires_at


def _active_session(db: Session, token: str) -> AdminSession | None:
    return db.scalars(
        select(AdminSession).where(
            AdminSession.token_hash == hash_token(token),
            AdminSession.revoked_at.is_(None),
            AdminSession.expires_at > datetime.now(UTC),
        )
    ).first()


def resolve_admin(db: Session, token: str) -> Admin | None:
    session = _active_session(db, token)
    return db.get(Admin, session.admin_id) if session else None


def logout(db: Session, token: str) -> None:
    session = _active_session(db, token)
    if session is not None:
        session.revoked_at = datetime.now(UTC)
        db.flush()
