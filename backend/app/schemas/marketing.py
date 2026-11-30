"""Marketing draft shapes, one per channel. Limits fit the channels (an ad headline is short)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Channel = Literal["product_copy", "social", "email", "ad"]


def _limit(n: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=n)


Text40 = Annotated[str, _limit(40)]
Text80 = Annotated[str, _limit(80)]
Text90 = Annotated[str, _limit(90)]
Text125 = Annotated[str, _limit(125)]
Text500 = Annotated[str, _limit(500)]
Text1200 = Annotated[str, _limit(1200)]
Text2000 = Annotated[str, _limit(2000)]
Hashtag = Annotated[str, StringConstraints(pattern=r"^#[A-Za-z0-9_]{1,30}$")]


class ProductCopyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    headline: Text80
    body: Text1200


class SocialIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caption: Text500
    hashtags: Annotated[list[Hashtag], Field(max_length=8)] = []


class EmailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: Text90
    body: Text2000


class AdIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    headline: Text40
    primary_text: Text125


CHANNEL_MODELS: dict[str, type[BaseModel]] = {
    "product_copy": ProductCopyIn,
    "social": SocialIn,
    "email": EmailIn,
    "ad": AdIn,
}
LIMITS: dict[str, dict[str, int]] = {
    "product_copy": {"headline": 80, "body": 1200},
    "social": {"caption": 500},
    "email": {"subject": 90, "body": 2000},
    "ad": {"headline": 40, "primary_text": 125},
}

KeyFact = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class DraftIn(BaseModel):
    """A hand-written (or edited) version. The content is validated by its channel's model."""

    model_config = ConfigDict(extra="forbid")
    channel: Channel
    content: dict[str, Any]
    key_facts: Annotated[list[KeyFact], Field(max_length=10)] = []


class FindingOut(BaseModel):
    rule: str
    severity: str
    message: str
    excerpt: str


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    channel: str
    version: int
    content: dict[str, Any]
    key_facts: list[str]
    findings: list[FindingOut]
    blocked: bool = False
    rules_version: str
    source: str
    model: str | None
    prompt_version: str | None
    status: str
    reviewed_at: datetime | None
    review_reason: str | None
    created_at: datetime


class MarketingView(BaseModel):
    drafts: dict[str, DraftOut]


class GenerateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channels: Annotated[list[Channel], Field(min_length=1, max_length=4)]
    tone: Literal["friendly", "premium", "simple"] = "friendly"
    key_facts: Annotated[list[KeyFact], Field(max_length=10)] = []

    @field_validator("channels")
    @classmethod
    def _unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Each channel once")
        return value


class GenerateOut(BaseModel):
    drafts: dict[str, DraftOut]
    failed: dict[str, str]


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
