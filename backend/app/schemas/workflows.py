"""Request/response models for workflows and approvals."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class PipelineStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: uuid.UUID
    selling_price: Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class WorkflowRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    product_id: uuid.UUID
    status: str
    waiting_for: str | None
    message: str | None
    outcome: str | None
    error: str | None
    selling_price: Decimal | None
    approval_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    action_type: str
    payload: dict[str, Any]
    payload_hash: str
    status: str
    decided_at: datetime | None
    reason: str | None
    executed_at: datetime | None
    outcome: str | None
    created_at: datetime


class DecisionIn(BaseModel):
    """The admin must quote the payload hash they saw: a changed action needs a new look."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    payload_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
