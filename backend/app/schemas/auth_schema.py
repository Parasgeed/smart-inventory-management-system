"""Pydantic V2 schemas for authentication, multi-tenant onboarding, and RBAC."""

from datetime import datetime
import re
from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

PASSWORD_RULE_MESSAGE = (
    "Password must be at least 10 characters (max 72 UTF-8 bytes) and include "
    "at least one uppercase letter, one lowercase letter, and one digit."
)

INVITABLE_ROLE_NAMES = frozenset({"admin", "manager", "staff", "user", "viewer"})


def validate_strong_password(value: str) -> str:
    """Enforce password strength and bcrypt UTF-8 byte-length ceiling."""
    if not isinstance(value, str) or len(value) < 10:
        raise ValueError(PASSWORD_RULE_MESSAGE)
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 UTF-8 bytes.")
    if not re.search(r"[A-Z]", value):
        raise ValueError(PASSWORD_RULE_MESSAGE)
    if not re.search(r"[a-z]", value):
        raise ValueError(PASSWORD_RULE_MESSAGE)
    if not re.search(r"[0-9]", value):
        raise ValueError(PASSWORD_RULE_MESSAGE)
    return value


def normalize_username(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if len(cleaned) < 3 or len(cleaned) > 30:
        raise ValueError("Username must be between 3 and 30 characters.")
    if not re.fullmatch(r"[a-z0-9_]+", cleaned):
        raise ValueError(
            "Username may only contain letters, numbers, and underscores."
        )
    return cleaned


def normalize_email(value: str) -> str:
    return str(value).strip().lower()


class SignupRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=120)
    full_name: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=3, max_length=30)
    email: EmailStr
    password: str

    @field_validator("organization_name", "full_name")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned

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


class SignupResponse(BaseModel):
    message: str
    email: str
    organization_slug: str
    organization_name: str
    verification_sent: bool
    dev_verification_url: Optional[str] = None


class AdminMemberCreate(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    email: EmailStr
    full_name: Optional[str] = Field(default=None, max_length=120)
    password: str
    role_id: Optional[int] = Field(default=None, gt=0)
    role_name: Optional[str] = None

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

    @field_validator("role_name")
    @classmethod
    def _validate_role_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if cleaned == "owner":
            raise ValueError("Cannot assign owner role via member registration.")
        if cleaned not in INVITABLE_ROLE_NAMES:
            raise ValueError(
                f"Invalid role_name. Allowed: {sorted(INVITABLE_ROLE_NAMES)}"
            )
        return cleaned


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: EmailStr) -> str:
        return normalize_email(v)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = Field(default=None, max_length=512)


class UserSummary(BaseModel):
    id: int
    username: str
    full_name: Optional[str] = None
    email: str
    role_id: int
    role_name: str
    organization_id: int
    organization_name: str
    organization_slug: str
    is_active: bool
    email_verified: bool
    is_demo: bool = False
    last_login_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary


class DemoTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    is_demo: bool = True
    user: UserSummary


class InvitationCreate(BaseModel):
    email: EmailStr
    role_name: Optional[str] = None
    role_id: Optional[int] = Field(default=None, gt=0)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: EmailStr) -> str:
        return normalize_email(v)

    @field_validator("role_name")
    @classmethod
    def _validate_role_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if cleaned == "owner":
            raise ValueError("Inviting the 'owner' role is not permitted.")
        if cleaned not in INVITABLE_ROLE_NAMES:
            raise ValueError(
                f"Role must be one of: {', '.join(sorted(INVITABLE_ROLE_NAMES))}."
            )
        return cleaned

    @model_validator(mode="after")
    def _require_role_selector(self) -> "InvitationCreate":
        if not self.role_name and self.role_id is None:
            raise ValueError("Either role_name or role_id must be provided.")
        return self


class InvitationResponse(BaseModel):
    id: int
    organization_id: int
    email: str
    role_id: int
    role_name: str
    status: str
    expires_at: datetime
    accepted_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    invited_by: int
    created_at: datetime
    email_sent: Optional[bool] = None
    dev_invite_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class InvitationAccept(BaseModel):
    token: str = Field(min_length=10, max_length=512)
    username: Optional[str] = None
    full_name: Optional[str] = Field(default=None, max_length=120)
    password: Optional[str] = None

    @field_validator("username")
    @classmethod
    def _validate_username(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        return normalize_username(v)

    @field_validator("full_name")
    @classmethod
    def _strip_full_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        return validate_strong_password(v)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=512)


class ResendVerificationRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: EmailStr) -> str:
        return normalize_email(v)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: EmailStr) -> str:
        return normalize_email(v)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=512)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        return validate_strong_password(v)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        return validate_strong_password(v)


class AdminUserUpdate(BaseModel):
    role_id: Optional[int] = Field(default=None, gt=0)
    is_active: Optional[bool] = None
    full_name: Optional[str] = Field(default=None, max_length=120)

    @field_validator("full_name")
    @classmethod
    def _strip_full_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("full_name cannot be empty.")
        return cleaned


class RoleResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AuditLogResponse(BaseModel):
    id: int
    organization_id: Optional[int] = None
    actor_user_id: Optional[int] = None
    actor_email: Optional[str] = None
    event_type: str
    target_type: Optional[str] = None
    target_id: Optional[str] = None
    ip_address: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    message: str
    dev_verification_url: Optional[str] = None
    dev_reset_url: Optional[str] = None
