"""FastAPI authentication and multi-tenant membership dependencies."""

from dataclasses import dataclass
from datetime import timezone
import posixpath
from typing import Any, Dict

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.auth.auth import (
    DEMO_ORG_SLUG,
    DEMO_RESTRICTED_MESSAGE,
    DEMO_USER_EMAIL,
    verify_token,
)
from app.database.database import get_db
from app.models.membership_model import Membership
from app.models.organization_model import Organization
from app.models.user_model import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

# Deny-by-default allowlist for read-only demo workspace sessions.
DEMO_ALLOWED_METHODS_PREFLIGHT = frozenset({"OPTIONS", "HEAD"})
DEMO_ALLOWED_ENDPOINTS: Dict[str, Dict[str, tuple[str, ...]]] = {
    "GET": {
        "exact": (
            "/api/v1/auth/me",
            "/api/v1/settings/public",
        ),
        "prefixes": (
            "/api/v1/dashboard",
            "/api/v1/products",
            "/api/v1/categories",
            "/api/v1/suppliers",
            "/api/v1/customers",
            "/api/v1/purchases",
            "/api/v1/purchase-returns",
            "/api/v1/sales-orders",
            "/api/v1/sales-returns",
            "/api/v1/invoices",
            "/api/v1/payments",
            "/api/v1/inventory-logs",
            "/api/v1/reports",
            "/api/v1/search",
            "/api/v1/notifications",
            "/api/v1/forecast/readiness",
        ),
    },
    "POST": {
        "exact": (
            "/api/v1/forecast/demand",
            "/api/v1/forecast/backtest",
            "/api/v1/auth/logout",
        ),
        "prefixes": (),
    },
}


def _normalize_request_path(path: str) -> str:
    """Normalize URL path to prevent traversal or trailing/double-slash bypasses."""
    if not path:
        return "/"
    normalized = posixpath.normpath(path)
    normalized = "/" + normalized.lstrip("/")
    if len(normalized) > 1 and normalized.endswith("/"):
        normalized = normalized.rstrip("/")
    return normalized


def is_demo_endpoint_allowed(method: str, path: str) -> bool:
    """Return True only when the method and path match DEMO_ALLOWED_ENDPOINTS."""
    upper_method = (method or "").upper()
    if upper_method in DEMO_ALLOWED_METHODS_PREFLIGHT:
        return True

    rules = DEMO_ALLOWED_ENDPOINTS.get(upper_method)
    if not rules:
        return False

    normalized_path = _normalize_request_path(path)
    if normalized_path in rules["exact"]:
        return True

    for prefix in rules["prefixes"]:
        if normalized_path == prefix or normalized_path.startswith(prefix + "/"):
            return True

    return False


def enforce_demo_access(request: Request) -> None:
    """Deny any non-allowlisted endpoint for demo sessions with HTTP 403."""
    if not is_demo_endpoint_allowed(request.method, request.url.path):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=DEMO_RESTRICTED_MESSAGE,
        )


def _is_demo_context(
    payload: Dict[str, Any],
    user: User,
    organization: Organization | None = None,
) -> bool:
    if payload.get("is_demo") is True:
        return True
    if (user.email or "").strip().lower() == DEMO_USER_EMAIL:
        return True
    if organization is not None:
        if (organization.slug or "").strip().lower() == DEMO_ORG_SLUG:
            return True
        if (organization.plan or "").strip().lower() == "demo":
            return True
    return False


@dataclass
class AuthContext:
    """Resolved authenticated user and active workspace membership context."""

    user: User
    organization: Organization
    membership: Membership
    role_name: str
    organization_id: int
    role_id: int
    is_demo: bool = False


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
    request: Request,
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

    if _is_demo_context(payload, user):
        enforce_demo_access(request)

    return user


def get_current_membership(
    request: Request,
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

    role_name = membership.role.name.lower()
    is_demo = _is_demo_context(payload, current_user, membership.organization)

    if is_demo:
        if (
            (membership.organization.slug or "").strip().lower() != DEMO_ORG_SLUG
            or (membership.organization.plan or "").strip().lower() != "demo"
            or (current_user.email or "").strip().lower() != DEMO_USER_EMAIL
            or role_name != "viewer"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Demo sessions are restricted to the dedicated read-only demo workspace.",
            )
        enforce_demo_access(request)

    return AuthContext(
        user=current_user,
        organization=membership.organization,
        membership=membership,
        role_name=role_name,
        organization_id=membership.organization_id,
        role_id=membership.role_id,
        is_demo=is_demo,
    )


def get_current_org_id(
    ctx: AuthContext = Depends(get_current_membership),
) -> int:
    """Return the active organization ID for the authenticated request."""
    return ctx.organization_id
