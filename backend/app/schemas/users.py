"""Request models for user administration."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security import Role
from app.schemas.auth import _strip

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128  # bounds argon2 work per request


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    role: Role

    _strip_email = field_validator("email", mode="before")(_strip)
