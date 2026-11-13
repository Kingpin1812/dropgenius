"""User accounts."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import Role, hash_password
from app.models import User
from app.services.audit import record_audit


class EmailAlreadyExists(Exception):
    pass


def normalize_email(email: str) -> str:
    """Canonical form used for storage and lookup: trimmed and lower-cased."""
    return email.strip().lower()


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    role: Role,
    actor_user_id: uuid.UUID | None,
    request_id: str | None,
) -> User:
    """Create a user and its audit record (flushed, not committed)."""
    normalized = normalize_email(email)
    if db.scalars(select(User.id).where(User.email == normalized)).first() is not None:
        raise EmailAlreadyExists
    user = User(email=normalized, password_hash=hash_password(password), role=role)
    try:
        # Savepoint: a concurrent duplicate fails here without poisoning the outer transaction.
        with db.begin_nested():
            db.add(user)
    except IntegrityError:
        raise EmailAlreadyExists from None
    record_audit(
        db,
        action="user.created",
        actor_user_id=actor_user_id,
        request_id=request_id,
        entity_type="user",
        entity_id=str(user.id),
        details={"email": normalized, "role": role},
    )
    return user


def list_users(db: Session, *, limit: int, offset: int) -> list[User]:
    return list(
        db.scalars(select(User).order_by(User.created_at, User.email).limit(limit).offset(offset))
    )
