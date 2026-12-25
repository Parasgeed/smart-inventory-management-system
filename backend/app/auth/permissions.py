"""Role-based access control (RBAC) helpers and FastAPI dependencies."""

from typing import Callable, FrozenSet

from fastapi import Depends, HTTPException, status

from app.auth.dependencies import AuthContext, get_current_membership

ROLE_RANK = {
    "viewer": 10,
    "user": 20,
    "staff": 30,
    "manager": 40,
    "admin": 50,
    "owner": 60,
}

ADMIN_ROLES: FrozenSet[str] = frozenset({"owner", "admin"})
INVITABLE_ROLES: FrozenSet[str] = frozenset(
    {"admin", "manager", "staff", "user", "viewer"}
)


def role_rank(role_name: str) -> int:
    """Return numeric privilege rank for a role name."""
    return ROLE_RANK.get((role_name or "").strip().lower(), 0)


def can_assign_role(actor_role: str, target_role: str) -> bool:
    """Return True if an actor with actor_role may assign target_role."""
    actor = (actor_role or "").strip().lower()
    target = (target_role or "").strip().lower()
    if actor not in ADMIN_ROLES or target not in INVITABLE_ROLES:
        return False
    return role_rank(target) <= role_rank(actor)


def admin_required(current_user):
    """Ensure the caller has owner or admin privileges.

    Accepts either an AuthContext or a SQLAlchemy User object for
    backward compatibility with domain routes.
    """
    if isinstance(current_user, AuthContext):
        resolved_role = current_user.role_name.lower()
    else:
        resolved_role = (
            current_user.role.name.lower()
            if getattr(current_user, "role", None) and current_user.role.name
            else ""
        )

    if resolved_role not in ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required.",
        )

    return current_user


def require_roles(*allowed_roles: str) -> Callable:
    """FastAPI dependency factory enforcing active membership with one of allowed_roles."""
    normalized = frozenset(r.strip().lower() for r in allowed_roles)

    def _checker(
        ctx: AuthContext = Depends(get_current_membership),
    ) -> AuthContext:
        if ctx.role_name.lower() not in normalized:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return ctx

    return _checker
