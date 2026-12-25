"""User Pydantic V2 schemas (no privilege-escalating role_id on public signup)."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.auth_schema import (
    normalize_email,
    normalize_username,
    validate_strong_password,
)


class UserCreate(BaseModel):
    """Public-safe user creation payload without role_id."""

    username: str = Field(min_length=3, max_length=30)
    email: EmailStr
    full_name: Optional[str] = Field(default=None, max_length=120)
    password: str

    @field_validator("username")
    @classmethod
    def _validate_username(cls, v: str) -> str:
        return normalize_username(v)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: EmailStr) -> str:
        return normalize_email(v)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        return validate_strong_password(v)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: EmailStr) -> str:
        return normalize_email(v)


class UserResponse(BaseModel):
    id: int
    username: str
    full_name: Optional[str] = None
    email: EmailStr
    role_id: int
    organization_id: Optional[int] = None
    is_active: bool
    email_verified: bool = False
    last_login_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class UserUpdate(BaseModel):
    role_id: Optional[int] = Field(default=None, gt=0)
    is_active: Optional[bool] = None
    full_name: Optional[str] = Field(default=None, max_length=120)
    password: Optional[str] = None

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return validate_strong_password(v)
