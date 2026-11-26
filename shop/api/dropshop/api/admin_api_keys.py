"""Admin: API keys for integrations such as DropGenius."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from dropshop.deps import CurrentAdmin, DbSession
from dropshop.models import ApiKey
from dropshop.services import api_keys

router = APIRouter(prefix="/api/v1/admin/api-keys", tags=["admin"])


class ApiKeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    scope: Literal["read", "read_write"]


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    scope: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class NewApiKeyOut(ApiKeyOut):
    key: str  # shown this once only


@router.get("")
def list_keys(admin: CurrentAdmin, db: DbSession) -> list[ApiKeyOut]:
    return [ApiKeyOut.model_validate(k) for k in api_keys.list_keys(db)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_key(body: ApiKeyIn, admin: CurrentAdmin, db: DbSession) -> NewApiKeyOut:
    key, raw = api_keys.create_key(db, body.name, body.scope)
    db.commit()
    return NewApiKeyOut.model_validate({**ApiKeyOut.model_validate(key).model_dump(), "key": raw})


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_key(key_id: uuid.UUID, admin: CurrentAdmin, db: DbSession) -> Response:
    key = db.get(ApiKey, key_id)
    if key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")
    api_keys.revoke(db, key)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
