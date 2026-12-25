"""FastAPI authentication and multi-tenant membership dependencies."""

from dataclasses import dataclass
from datetime import timezone
from typing import Any, Dict

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.auth.auth import verify_token
from app.database.database import get_db
from app.models.membership_model import Membership
from app.models.organization_model import Organization
from app.models.user_model import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


@dataclass
class AuthContext:
    """Resolved authenticated user and active workspace membership context."""

    user: User
    organization: Organization
    membership: Membership
    role_name: str
    organization_id: int
    role_id: int


def _unauthorized(detail: str = "Could not validate credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_token_payload(token: str = Depends(oauth2_scheme)) -> Dict[str, Any]:
    """Verify the Bearer access token and return its decoded claims."""
    payload = verify_token(token)
    if payload is None:
        raise _unauthorized("Invalid or expired access token")
    return payload


def get_current_user(
    payload: Dict[str, Any] = Depends(get_token_payload),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated, active user from JWT claims."""
    user_id = payload.get("user_id")
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        raise _unauthorized("Invalid token subject")

    if payload.get("type") != "access":
        raise _unauthorized("Invalid token type")

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == user_id)
        .first()
    )

    if not user or user.deleted_at is not None or user.is_active is not True:
        raise _unauthorized("User account is inactive or not found")

    if "token_version" not in payload:
        raise _unauthorized("Missing token version")
    token_version = payload.get("token_version")
    if not isinstance(token_version, int) or isinstance(token_version, bool):
        raise _unauthorized("Invalid token version")
    if token_version != (user.token_version or 0):
        raise _unauthorized("Token has been revoked")

    if user.password_changed_at is not None:
        pwd_changed = user.password_changed_at
        if pwd_changed.tzinfo is None:
            pwd_changed = pwd_changed.replace(tzinfo=timezone.utc)
        iat = payload.get("iat")
        if (
            iat is None
            or not isinstance(iat, (int, float))
            or int(iat) < int(pwd_changed.timestamp())
        ):
            raise _unauthorized("Token invalidated due to password change")

    return user


def get_current_membership(
    payload: Dict[str, Any] = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve the active Membership and active Organization for the current request."""
    org_id = payload.get("org_id")
    if org_id is None:
        org_id = current_user.organization_id

    if not isinstance(org_id, int) or isinstance(org_id, bool):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active workspace membership associated with this session.",
        )

    membership = (
        db.query(Membership)
        .options(
            joinedload(Membership.organization),
            joinedload(Membership.role),
        )
        .filter(
            Membership.user_id == current_user.id,
            Membership.organization_id == org_id,
            Membership.status == "active",
        )
        .first()
    )

    if (
        not membership
        or not membership.organization
        or membership.organization.status != "active"
        or not membership.role
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active workspace membership found for this organization.",
        )

    return AuthContext(
        user=current_user,
        organization=membership.organization,
        membership=membership,
        role_name=membership.role.name.lower(),
        organization_id=membership.organization_id,
        role_id=membership.role_id,
    )


def get_current_org_id(
    ctx: AuthContext = Depends(get_current_membership),
) -> int:
    """Return the active organization ID for the authenticated request."""
    return ctx.organization_id
