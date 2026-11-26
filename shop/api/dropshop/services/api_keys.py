"""API keys for integrations. Callers commit."""

import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from dropshop.models import ApiKey
from dropshop.security import hash_token

PREFIX = "dsk_"
SHOWN = 12  # characters of the key kept (and shown) to recognise it later


def create_key(db: Session, name: str, scope: str) -> tuple[ApiKey, str]:
    """The new key row and the full key. The full key is never stored or shown again."""
    raw = PREFIX + secrets.token_urlsafe(32)
    key = ApiKey(name=name, prefix=raw[:SHOWN], key_hash=hash_token(raw), scope=scope)
    db.add(key)
    db.flush()
    return key, raw


def resolve_key(db: Session, raw: str) -> ApiKey | None:
    """The live key behind `raw`, or None. Records when it was last used."""
    if not raw.startswith(PREFIX):
        return None
    key = db.scalars(
        select(ApiKey).where(ApiKey.key_hash == hash_token(raw), ApiKey.revoked_at.is_(None))
    ).first()
    if key is not None:
        key.last_used_at = datetime.now(UTC)
        db.flush()
    return key


def list_keys(db: Session) -> list[ApiKey]:
    return list(db.scalars(select(ApiKey).order_by(ApiKey.created_at.desc(), ApiKey.id.desc())))


def revoke(db: Session, key: ApiKey) -> None:
    if key.revoked_at is None:
        key.revoked_at = datetime.now(UTC)
        db.flush()
