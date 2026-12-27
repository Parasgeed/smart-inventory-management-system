"""Authentication, multi-tenant onboarding, invitations, RBAC, and audit routes."""

from datetime import datetime, timedelta, timezone
import json
import logging
import os
import secrets
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth.auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    DEMO_ORG_SLUG,
    DEMO_RESTRICTED_MESSAGE,
    DEMO_TOKEN_EXPIRE_MINUTES,
    DEMO_USER_EMAIL,
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    generate_opaque_token,
    hash_opaque_token,
    is_demo_enabled,
    slugify_org_name,
)
from app.auth.dependencies import AuthContext, get_current_membership
from app.auth.permissions import (
    ADMIN_ROLES,
    INVITABLE_ROLES,
    can_assign_role,
    require_roles,
    role_rank,
)
from app.auth.rate_limit import get_client_ip, rate_limit
from app.auth.security import hash_password, verify_password, verify_password_dummy
from app.database.database import get_db
from app.models.audit_log_model import AuditLog
from app.models.invitation_model import Invitation
from app.models.membership_model import Membership
from app.models.one_time_token_model import OneTimeToken
from app.models.organization_model import Organization
from app.models.refresh_token_model import RefreshToken
from app.models.role_model import Role
from app.models.user_model import User
from app.schemas.auth_schema import (
    AdminMemberCreate,
    AdminUserUpdate,
    AuditLogResponse,
    ChangePasswordRequest,
    DemoTokenResponse,
    ForgotPasswordRequest,
    InvitationAccept,
    InvitationCreate,
    InvitationResponse,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    RoleResponse,
    SignupRequest,
    SignupResponse,
    TokenResponse,
    UserSummary,
    VerifyEmailRequest,
)
from app.services.audit_service import log_auth_event
from app.services.email_service import (
    send_invitation_email,
    send_password_reset_email,
    send_verification_email,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])

MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
VERIFY_EMAIL_TTL_HOURS = 24
RESET_PASSWORD_TTL_HOURS = 1
INVITATION_TTL_DAYS = 7


def _get_env() -> str:
    return os.getenv("ENV", "production").strip().lower()


def _is_production() -> bool:
    return _get_env() == "production"


def _allow_dev_auth_links() -> bool:
    return (
        _get_env() in {"development", "test"}
        and os.getenv("ALLOW_DEV_AUTH_LINKS", "false").strip().lower() == "true"
    )


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_role_by_name(db: Session, name: str) -> Optional[Role]:
    return (
        db.query(Role)
        .filter(func.lower(Role.name) == name.strip().lower())
        .first()
    )


def _generate_unique_org_slug(db: Session, org_name: str) -> str:
    base_slug = slugify_org_name(org_name, max_length=80)
    candidate = base_slug
    if (
        db.query(Organization.id)
        .filter(func.lower(Organization.slug) == candidate)
        .first()
        is None
    ):
        return candidate

    for idx in range(2, 50):
        candidate = f"{base_slug}-{idx}"
        if (
            db.query(Organization.id)
            .filter(func.lower(Organization.slug) == candidate)
            .first()
            is None
        ):
            return candidate

    return f"{base_slug}-{secrets.token_hex(4)}"


def _is_demo_email(email: Optional[str]) -> bool:
    return (email or "").strip().lower() == DEMO_USER_EMAIL


def _build_user_summary(
    user: User,
    organization: Organization,
    role: Role,
    is_demo: bool = False,
) -> UserSummary:
    return UserSummary(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        role_id=role.id,
        role_name=role.name.lower(),
        organization_id=organization.id,
        organization_name=organization.name,
        organization_slug=organization.slug,
        is_active=bool(user.is_active),
        email_verified=user.email_verified_at is not None,
        is_demo=is_demo,
        last_login_at=user.last_login_at,
    )


def _create_refresh_token_row(
    db: Session,
    user_id: int,
    organization_id: int,
    request: Optional[Request],
    family_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> tuple[str, RefreshToken]:
    issued_at = now or datetime.now(timezone.utc)
    raw_refresh = generate_opaque_token()
    ip_address = get_client_ip(request)[:64] if request is not None else None
    user_agent_raw = request.headers.get("user-agent") if request is not None else None
    user_agent = user_agent_raw[:512] if user_agent_raw else None

    row = RefreshToken(
        user_id=user_id,
        organization_id=organization_id,
        token_hash=hash_opaque_token(raw_refresh),
        family_id=family_id or uuid.uuid4().hex,
        ip_address=ip_address,
        user_agent=user_agent,
        expires_at=issued_at + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(row)
    db.flush()
    return raw_refresh, row


def _issue_token_pair(
    db: Session,
    user: User,
    organization: Organization,
    role: Role,
    request: Optional[Request],
    family_id: Optional[str] = None,
    now: Optional[datetime] = None,
) -> tuple[TokenResponse, RefreshToken]:
    issued_at = now or datetime.now(timezone.utc)
    access_token = create_access_token(
        data={
            "sub": user.email,
            "user_id": user.id,
            "org_id": organization.id,
            "role_id": role.id,
            "role": role.name.lower(),
            "token_version": user.token_version or 0,
        },
        issued_at=issued_at,
    )
    raw_refresh, refresh_row = _create_refresh_token_row(
        db=db,
        user_id=user.id,
        organization_id=organization.id,
        request=request,
        family_id=family_id,
        now=issued_at,
    )
    response = TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        token_type="bearer",
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_build_user_summary(user, organization, role),
    )
    return response, refresh_row


def _revoke_all_user_tokens(db: Session, user_id: int, now: datetime) -> int:
    return (
        db.query(RefreshToken)
        .filter(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .update({"revoked_at": now}, synchronize_session=False)
    )


def _revoke_user_org_tokens(
    db: Session, user_id: int, organization_id: int, now: datetime
) -> int:
    return (
        db.query(RefreshToken)
        .filter(
            RefreshToken.user_id == user_id,
            RefreshToken.organization_id == organization_id,
            RefreshToken.revoked_at.is_(None),
        )
        .update({"revoked_at": now}, synchronize_session=False)
    )


def _create_one_time_token(
    db: Session,
    user_id: int,
    purpose: str,
    ttl_hours: int,
    now: datetime,
) -> str:
    # Invalidate any prior unused tokens for the same user & purpose.
    db.query(OneTimeToken).filter(
        OneTimeToken.user_id == user_id,
        OneTimeToken.purpose == purpose,
        OneTimeToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)

    raw_token = generate_opaque_token()
    db.add(
        OneTimeToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_opaque_token(raw_token),
            expires_at=now + timedelta(hours=ttl_hours),
        )
    )
    return raw_token


def _resolve_active_membership_for_user(
    db: Session,
    user: User,
    preferred_org_id: Optional[int] = None,
) -> Optional[Membership]:
    target_org_id = preferred_org_id or user.organization_id
    if target_org_id is not None:
        membership = (
            db.query(Membership)
            .options(
                joinedload(Membership.organization),
                joinedload(Membership.role),
            )
            .join(Organization, Membership.organization_id == Organization.id)
            .filter(
                Membership.user_id == user.id,
                Membership.organization_id == target_org_id,
                Membership.status == "active",
                Organization.status == "active",
            )
            .first()
        )
        if membership:
            return membership

    return (
        db.query(Membership)
        .options(
            joinedload(Membership.organization),
            joinedload(Membership.role),
        )
        .join(Organization, Membership.organization_id == Organization.id)
        .filter(
            Membership.user_id == user.id,
            Membership.status == "active",
            Organization.status == "active",
        )
        .order_by(Membership.created_at.asc())
        .first()
    )


def _count_active_members_with_roles(
    db: Session,
    organization_id: int,
    role_names: set[str],
) -> int:
    return (
        db.query(Membership)
        .join(Role, Membership.role_id == Role.id)
        .join(User, Membership.user_id == User.id)
        .filter(
            Membership.organization_id == organization_id,
            Membership.status == "active",
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            func.lower(Role.name).in_([r.lower() for r in role_names]),
        )
        .count()
    )


def _resolve_role_selector(
    db: Session,
    role_id: Optional[int],
    role_name: Optional[str],
) -> Optional[Role]:
    if role_id is not None:
        return db.query(Role).filter(Role.id == role_id).first()
    if role_name is not None:
        return _get_role_by_name(db, role_name)
    return None


def _invitation_status(invite: Invitation, now: datetime) -> str:
    if invite.accepted_at is not None:
        return "accepted"
    if invite.revoked_at is not None:
        return "revoked"
    expires_at = _as_utc(invite.expires_at)
    if expires_at is not None and expires_at <= now:
        return "expired"
    return "pending"


def _perform_login(
    email: str,
    password: str,
    request: Request,
    db: Session,
) -> TokenResponse:
    normalized_email = (email or "").strip().lower()
    now = datetime.now(timezone.utc)

    if _is_demo_email(normalized_email):
        verify_password_dummy(password)
        log_auth_event(
            db,
            event_type="auth.login.failure",
            request=request,
            metadata={"reason": "demo_password_login_blocked"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(func.lower(User.email) == normalized_email)
        .first()
    )

    if not user or user.deleted_at is not None or user.is_active is not True:
        verify_password_dummy(password)
        log_auth_event(
            db,
            event_type="auth.login.failure",
            request=request,
            metadata={"reason": "invalid_credentials"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    locked_until = _as_utc(user.locked_until)
    if locked_until is not None and locked_until > now:
        verify_password_dummy(password)
        log_auth_event(
            db,
            event_type="auth.login.locked",
            organization_id=user.organization_id,
            actor_user_id=user.id,
            target_type="user",
            target_id=user.id,
            request=request,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account is temporarily locked due to repeated failed sign-in attempts. Please try again later.",
        )

    if not verify_password(password, user.password_hash):
        attempts = (user.failed_login_attempts or 0) + 1
        user.failed_login_attempts = attempts
        if attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        log_auth_event(
            db,
            event_type="auth.login.failure",
            organization_id=user.organization_id,
            actor_user_id=user.id,
            target_type="user",
            target_id=user.id,
            request=request,
            metadata={"reason": "bad_password", "failed_attempts": attempts},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.email_verified_at is None:
        log_auth_event(
            db,
            event_type="auth.login.unverified",
            organization_id=user.organization_id,
            actor_user_id=user.id,
            target_type="user",
            target_id=user.id,
            request=request,
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before signing in.",
        )

    membership = _resolve_active_membership_for_user(db, user)
    if not membership or not membership.organization or not membership.role:
        log_auth_event(
            db,
            event_type="auth.login.failure",
            organization_id=user.organization_id,
            actor_user_id=user.id,
            target_type="user",
            target_id=user.id,
            request=request,
            metadata={"reason": "no_active_membership"},
            commit=True,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active workspace membership found for this account.",
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    if user.organization_id is None:
        user.organization_id = membership.organization_id

    token_response, _ = _issue_token_pair(
        db=db,
        user=user,
        organization=membership.organization,
        role=membership.role,
        request=request,
        now=now,
    )

    log_auth_event(
        db,
        event_type="auth.login.success",
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        target_type="user",
        target_id=user.id,
        request=request,
    )
    db.commit()
    return token_response


# ---------------------------------------------------------------------------
# Public SaaS Workspace Signup
# ---------------------------------------------------------------------------


@router.post(
    "/signup",
    response_model=SignupResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_signup", max_requests=5, window_seconds=60))],
)
def signup_workspace(
    payload: SignupRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Create a new workspace organization, owner user, membership, and verification token."""
    existing = (
        db.query(User.id)
        .filter(
            (func.lower(User.email) == payload.email)
            | (func.lower(User.username) == payload.username)
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists.",
        )

    owner_role = _get_role_by_name(db, "owner")
    if owner_role is None:
        logger.error("Required 'owner' role is missing from the roles table.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Workspace provisioning is temporarily unavailable.",
        )

    now = datetime.now(timezone.utc)
    org_slug = _generate_unique_org_slug(db, payload.organization_name)

    try:
        org = Organization(
            name=payload.organization_name,
            slug=org_slug,
            plan="free",
            status="active",
        )
        db.add(org)
        db.flush()

        new_user = User(
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role_id=owner_role.id,
            organization_id=org.id,
            is_active=True,
            email_verified_at=None,
            token_version=0,
        )
        db.add(new_user)
        db.flush()

        membership = Membership(
            user_id=new_user.id,
            organization_id=org.id,
            role_id=owner_role.id,
            status="active",
        )
        db.add(membership)
        db.flush()

        raw_verify_token = _create_one_time_token(
            db=db,
            user_id=new_user.id,
            purpose="verify_email",
            ttl_hours=VERIFY_EMAIL_TTL_HOURS,
            now=now,
        )

        log_auth_event(
            db,
            event_type="auth.signup",
            organization_id=org.id,
            actor_user_id=new_user.id,
            target_type="user",
            target_id=new_user.id,
            request=request,
            metadata={"organization_slug": org.slug},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists.",
        )

    email_result = send_verification_email(
        to_email=payload.email,
        full_name=payload.full_name,
        raw_token=raw_verify_token,
    )
    dev_url = (
        email_result.get("preview_url")
        if (_allow_dev_auth_links() and email_result.get("mode") == "dev_link")
        else None
    )

    return SignupResponse(
        message="Workspace created successfully. Please verify your email address.",
        email=payload.email,
        organization_slug=org.slug,
        organization_name=org.name,
        verification_sent=bool(email_result.get("sent")),
        dev_verification_url=dev_url,
    )


# ---------------------------------------------------------------------------
# Admin-Locked Member Registration (Replaces Unsafe Public /register)
# ---------------------------------------------------------------------------


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    payload: AdminMemberCreate,
    request: Request,
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """Create a member inside the caller's organization (owner/admin only)."""
    existing = (
        db.query(User.id)
        .filter(
            (func.lower(User.email) == payload.email)
            | (func.lower(User.username) == payload.username)
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists.",
        )

    if payload.role_id is not None or payload.role_name is not None:
        target_role = _resolve_role_selector(db, payload.role_id, payload.role_name)
        if not target_role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specified role does not exist.",
            )
    else:
        target_role = (
            _get_role_by_name(db, "staff")
            or _get_role_by_name(db, "user")
        )
        if not target_role:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Default member role is not configured.",
            )

    if not can_assign_role(ctx.role_name, target_role.name):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not permitted to assign this role.",
        )

    now = datetime.now(timezone.utc)
    try:
        new_user = User(
            username=payload.username,
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role_id=target_role.id,
            organization_id=ctx.organization_id,
            is_active=True,
            email_verified_at=None,
            token_version=0,
        )
        db.add(new_user)
        db.flush()

        membership = Membership(
            user_id=new_user.id,
            organization_id=ctx.organization_id,
            role_id=target_role.id,
            status="active",
            invited_by=ctx.user.id,
        )
        db.add(membership)
        log_auth_event(
            db,
            event_type="auth.member.created",
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            target_type="user",
            target_id=new_user.id,
            request=request,
            metadata={"role": target_role.name.lower()},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists.",
        )

    return {
        "message": "User registered successfully",
        "user_id": new_user.id,
        "organization_id": ctx.organization_id,
        "role_name": target_role.name.lower(),
    }


# ---------------------------------------------------------------------------
# Read-Only Demo Workspace Session
# ---------------------------------------------------------------------------


@router.post(
    "/demo",
    response_model=DemoTokenResponse,
    dependencies=[Depends(rate_limit("auth_demo", max_requests=10, window_seconds=60))],
)
def login_demo_workspace(
    request: Request,
    db: Session = Depends(get_db),
):
    """Issue a short-lived, read-only access JWT for the dedicated demo workspace."""
    if not is_demo_enabled():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo workspace is currently disabled.",
        )

    demo_org = (
        db.query(Organization)
        .filter(
            func.lower(Organization.slug) == DEMO_ORG_SLUG,
            func.lower(Organization.plan) == "demo",
            Organization.status == "active",
        )
        .first()
    )
    demo_user = (
        db.query(User)
        .filter(
            func.lower(User.email) == DEMO_USER_EMAIL,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
        .first()
    )
    membership = None
    if demo_org is not None and demo_user is not None:
        membership = (
            db.query(Membership)
            .options(joinedload(Membership.role))
            .join(Role, Membership.role_id == Role.id)
            .filter(
                Membership.user_id == demo_user.id,
                Membership.organization_id == demo_org.id,
                Membership.status == "active",
                func.lower(Role.name) == "viewer",
            )
            .first()
        )

    if demo_org is None or demo_user is None or membership is None or membership.role is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo workspace is not yet seeded.",
        )

    now = datetime.now(timezone.utc)
    access_token = create_access_token(
        data={
            "sub": demo_user.email,
            "user_id": demo_user.id,
            "org_id": demo_org.id,
            "role_id": membership.role_id,
            "role": "viewer",
            "token_version": demo_user.token_version or 0,
        },
        expires_delta=timedelta(minutes=DEMO_TOKEN_EXPIRE_MINUTES),
        issued_at=now,
        is_demo=True,
    )

    log_auth_event(
        db,
        event_type="auth.demo.login",
        organization_id=demo_org.id,
        actor_user_id=demo_user.id,
        target_type="user",
        target_id=demo_user.id,
        request=request,
        commit=True,
    )

    return DemoTokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=DEMO_TOKEN_EXPIRE_MINUTES * 60,
        is_demo=True,
        user=_build_user_summary(
            demo_user,
            demo_org,
            membership.role,
            is_demo=True,
        ),
    )


# ---------------------------------------------------------------------------
# Login, Refresh & Logout
# ---------------------------------------------------------------------------


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[
        Depends(
            rate_limit(
                "auth_login",
                max_requests=10,
                window_seconds=60,
                include_email=True,
            )
        )
    ],
)
def login_user(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """OAuth2 form-encoded login endpoint (username field carries email)."""
    return _perform_login(
        email=form_data.username,
        password=form_data.password,
        request=request,
        db=db,
    )


@router.post(
    "/login/json",
    response_model=TokenResponse,
    dependencies=[
        Depends(
            rate_limit(
                "auth_login",
                max_requests=10,
                window_seconds=60,
                include_email=True,
            )
        )
    ],
)
def login_user_json(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """JSON login endpoint accepting {email, password}."""
    return _perform_login(
        email=payload.email,
        password=payload.password,
        request=request,
        db=db,
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("auth_refresh", max_requests=20, window_seconds=60))],
)
def refresh_tokens(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Rotate a valid refresh token with reuse detection across the token family."""
    now = datetime.now(timezone.utc)
    token_hash = hash_opaque_token(payload.refresh_token)
    token_row = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == token_hash)
        .with_for_update()
        .first()
    )

    if token_row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Reuse detection: revoked token presented again -> revoke whole family.
    if token_row.revoked_at is not None:
        db.query(RefreshToken).filter(
            RefreshToken.family_id == token_row.family_id,
            RefreshToken.revoked_at.is_(None),
        ).update({"revoked_at": now}, synchronize_session=False)
        log_auth_event(
            db,
            event_type="auth.refresh.reuse_detected",
            organization_id=token_row.organization_id,
            actor_user_id=token_row.user_id,
            target_type="refresh_token",
            target_id=token_row.id,
            request=request,
            metadata={"family_id": token_row.family_id},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expires_at = _as_utc(token_row.expires_at)
    if expires_at is None or expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == token_row.user_id)
        .first()
    )
    if not user or user.deleted_at is not None or user.is_active is not True:
        token_row.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if _is_demo_email(user.email):
        token_row.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=DEMO_RESTRICTED_MESSAGE,
        )

    membership = _resolve_active_membership_for_user(
        db, user, preferred_org_id=token_row.organization_id
    )
    if not membership or not membership.organization or not membership.role:
        token_row.revoked_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active workspace membership found.",
        )

    token_response, new_refresh_row = _issue_token_pair(
        db=db,
        user=user,
        organization=membership.organization,
        role=membership.role,
        request=request,
        family_id=token_row.family_id,
        now=now,
    )
    token_row.revoked_at = now
    token_row.replaced_by_id = new_refresh_row.id
    db.commit()
    return token_response


@router.post("/logout", response_model=MessageResponse, response_model_exclude_none=True)
def logout(
    request: Request,
    payload: Optional[LogoutRequest] = None,
    db: Session = Depends(get_db),
):
    """Revoke the provided refresh token if present."""
    now = datetime.now(timezone.utc)
    if payload and payload.refresh_token:
        token_hash = hash_opaque_token(payload.refresh_token)
        token_row = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_hash == token_hash)
            .first()
        )
        if token_row:
            if token_row.revoked_at is None:
                token_row.revoked_at = now
            log_auth_event(
                db,
                event_type="auth.logout",
                organization_id=token_row.organization_id,
                actor_user_id=token_row.user_id,
                request=request,
            )
            db.commit()
    return MessageResponse(message="Logged out successfully")


@router.post("/logout-all", response_model=MessageResponse, response_model_exclude_none=True)
def logout_all_devices(
    request: Request,
    ctx: AuthContext = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    """Invalidate all access and refresh tokens for the authenticated user."""
    if ctx.is_demo or _is_demo_email(ctx.user.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=DEMO_RESTRICTED_MESSAGE,
        )
    now = datetime.now(timezone.utc)
    ctx.user.token_version = (ctx.user.token_version or 0) + 1
    revoked_count = _revoke_all_user_tokens(db, ctx.user.id, now)
    log_auth_event(
        db,
        event_type="auth.logout_all",
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        target_type="user",
        target_id=ctx.user.id,
        request=request,
        metadata={"revoked_refresh_tokens": revoked_count},
    )
    db.commit()
    return MessageResponse(message="Logged out from all devices")


# ---------------------------------------------------------------------------
# Email Verification & Password Lifecycle
# ---------------------------------------------------------------------------


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(rate_limit("auth_verify_email", max_requests=10, window_seconds=60))],
)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Confirm a user's email address with a one-time verification token."""
    now = datetime.now(timezone.utc)
    token_hash = hash_opaque_token(payload.token)
    ott = (
        db.query(OneTimeToken)
        .filter(
            OneTimeToken.purpose == "verify_email",
            OneTimeToken.token_hash == token_hash,
        )
        .with_for_update()
        .first()
    )
    expires_at = _as_utc(ott.expires_at) if ott else None
    if not ott or ott.used_at is not None or expires_at is None or expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token.",
        )

    user = db.query(User).filter(User.id == ott.user_id).first()
    if not user or user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token.",
        )

    ott.used_at = now
    if user.email_verified_at is None:
        user.email_verified_at = now

    log_auth_event(
        db,
        event_type="auth.email_verified",
        organization_id=user.organization_id,
        actor_user_id=user.id,
        target_type="user",
        target_id=user.id,
        request=request,
    )
    db.commit()
    return MessageResponse(message="Email verified successfully.")


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    response_model_exclude_none=True,
    dependencies=[
        Depends(
            rate_limit(
                "auth_resend_verify",
                max_requests=5,
                window_seconds=60,
                include_email=True,
            )
        )
    ],
)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Send a fresh verification email without disclosing account existence."""
    generic_msg = (
        "If an unverified account exists for that email, a verification link has been sent. "
        "Please check your inbox and spam folder."
    )
    if _is_demo_email(payload.email):
        return MessageResponse(message=generic_msg)
    user = (
        db.query(User)
        .filter(func.lower(User.email) == payload.email)
        .first()
    )
    dev_url: Optional[str] = None
    if (
        user
        and user.deleted_at is None
        and user.is_active is True
        and user.email_verified_at is None
    ):
        now = datetime.now(timezone.utc)
        raw_token = _create_one_time_token(
            db=db,
            user_id=user.id,
            purpose="verify_email",
            ttl_hours=VERIFY_EMAIL_TTL_HOURS,
            now=now,
        )
        log_auth_event(
            db,
            event_type="auth.verification_resent",
            organization_id=user.organization_id,
            actor_user_id=user.id,
            target_type="user",
            target_id=user.id,
            request=request,
        )
        db.commit()
        email_result = send_verification_email(user.email, user.full_name, raw_token)
        if _allow_dev_auth_links() and email_result.get("mode") == "dev_link":
            dev_url = email_result.get("preview_url")

    return MessageResponse(message=generic_msg, dev_verification_url=dev_url)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    response_model_exclude_none=True,
    dependencies=[
        Depends(
            rate_limit(
                "auth_forgot_password",
                max_requests=5,
                window_seconds=60,
                include_email=True,
            )
        )
    ],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Initiate password reset without enumerating whether the email exists."""
    generic_msg = (
        "If an account exists with this email, a password reset link will be sent. "
        "Please check your inbox and spam folder."
    )
    if _is_demo_email(payload.email):
        return MessageResponse(message=generic_msg)
    user = (
        db.query(User)
        .filter(func.lower(User.email) == payload.email)
        .first()
    )
    dev_url: Optional[str] = None
    if user and user.deleted_at is None and user.is_active is True:
        now = datetime.now(timezone.utc)
        raw_token = _create_one_time_token(
            db=db,
            user_id=user.id,
            purpose="reset_password",
            ttl_hours=RESET_PASSWORD_TTL_HOURS,
            now=now,
        )
        log_auth_event(
            db,
            event_type="auth.password_reset.requested",
            organization_id=user.organization_id,
            actor_user_id=user.id,
            target_type="user",
            target_id=user.id,
            request=request,
        )
        db.commit()
        email_result = send_password_reset_email(user.email, user.full_name, raw_token)
        if _allow_dev_auth_links() and email_result.get("mode") == "dev_link":
            dev_url = email_result.get("preview_url")

    return MessageResponse(message=generic_msg, dev_reset_url=dev_url)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    response_model_exclude_none=True,
    dependencies=[Depends(rate_limit("auth_reset_password", max_requests=10, window_seconds=60))],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Reset a user's password via a valid one-time reset token and revoke sessions."""
    now = datetime.now(timezone.utc)
    token_hash = hash_opaque_token(payload.token)
    ott = (
        db.query(OneTimeToken)
        .filter(
            OneTimeToken.purpose == "reset_password",
            OneTimeToken.token_hash == token_hash,
        )
        .with_for_update()
        .first()
    )
    expires_at = _as_utc(ott.expires_at) if ott else None
    if not ott or ott.used_at is not None or expires_at is None or expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    user = db.query(User).filter(User.id == ott.user_id).first()
    if not user or user.deleted_at is not None or user.is_active is not True:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )

    if _is_demo_email(user.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=DEMO_RESTRICTED_MESSAGE,
        )

    ott.used_at = now
    user.password_hash = hash_password(payload.new_password)
    user.password_changed_at = now
    user.token_version = (user.token_version or 0) + 1
    user.failed_login_attempts = 0
    user.locked_until = None
    _revoke_all_user_tokens(db, user.id, now)

    log_auth_event(
        db,
        event_type="auth.password_reset.completed",
        organization_id=user.organization_id,
        actor_user_id=user.id,
        target_type="user",
        target_id=user.id,
        request=request,
    )
    db.commit()
    return MessageResponse(message="Password reset successfully. Please log in again.")


@router.post(
    "/change-password",
    response_model=TokenResponse,
    dependencies=[
        Depends(rate_limit("auth_change_password", max_requests=5, window_seconds=60))
    ],
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    ctx: AuthContext = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    """Change the authenticated user's password and rotate all sessions."""
    if ctx.is_demo or _is_demo_email(ctx.user.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=DEMO_RESTRICTED_MESSAGE,
        )
    if not verify_password(payload.current_password, ctx.user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    now = datetime.now(timezone.utc)
    ctx.user.password_hash = hash_password(payload.new_password)
    ctx.user.password_changed_at = now
    ctx.user.token_version = (ctx.user.token_version or 0) + 1
    _revoke_all_user_tokens(db, ctx.user.id, now)

    token_response, _ = _issue_token_pair(
        db=db,
        user=ctx.user,
        organization=ctx.organization,
        role=ctx.membership.role,
        request=request,
        now=now,
    )

    log_auth_event(
        db,
        event_type="auth.password_changed",
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        target_type="user",
        target_id=ctx.user.id,
        request=request,
    )
    db.commit()
    return token_response


# ---------------------------------------------------------------------------
# Workspace Invitations
# ---------------------------------------------------------------------------


@router.post(
    "/invitations",
    response_model=InvitationResponse,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation(
    payload: InvitationCreate,
    request: Request,
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """Invite a new or existing user to the caller's organization."""
    target_role = _resolve_role_selector(db, payload.role_id, payload.role_name)
    if not target_role:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Specified role does not exist.",
        )

    if target_role.name.lower() == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inviting the 'owner' role is not permitted.",
        )

    if not can_assign_role(ctx.role_name, target_role.name):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not permitted to invite users with this role.",
        )

    existing_member = (
        db.query(Membership)
        .join(User, Membership.user_id == User.id)
        .filter(
            Membership.organization_id == ctx.organization_id,
            Membership.status == "active",
            func.lower(User.email) == payload.email,
        )
        .first()
    )
    if existing_member:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email is already an active member of this workspace.",
        )

    now = datetime.now(timezone.utc)
    # Revoke any earlier pending invitation for the same org + email.
    db.query(Invitation).filter(
        Invitation.organization_id == ctx.organization_id,
        func.lower(Invitation.email) == payload.email,
        Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None),
    ).update({"revoked_at": now}, synchronize_session=False)

    raw_token = generate_opaque_token()
    invite = Invitation(
        organization_id=ctx.organization_id,
        email=payload.email,
        role_id=target_role.id,
        token_hash=hash_opaque_token(raw_token),
        expires_at=now + timedelta(days=INVITATION_TTL_DAYS),
        invited_by=ctx.user.id,
    )
    db.add(invite)
    db.flush()

    log_auth_event(
        db,
        event_type="auth.invitation.created",
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        target_type="invitation",
        target_id=invite.id,
        request=request,
        metadata={"email": payload.email, "role": target_role.name.lower()},
    )
    db.commit()
    db.refresh(invite)

    email_result = send_invitation_email(
        to_email=payload.email,
        organization_name=ctx.organization.name,
        role_name=target_role.name.lower(),
        inviter_name=ctx.user.full_name or ctx.user.username,
        raw_token=raw_token,
    )
    dev_url = (
        email_result.get("preview_url")
        if (_allow_dev_auth_links() and email_result.get("mode") == "dev_link")
        else None
    )

    return InvitationResponse(
        id=invite.id,
        organization_id=invite.organization_id,
        email=invite.email,
        role_id=invite.role_id,
        role_name=target_role.name.lower(),
        status=_invitation_status(invite, now),
        expires_at=invite.expires_at,
        accepted_at=invite.accepted_at,
        revoked_at=invite.revoked_at,
        invited_by=invite.invited_by,
        created_at=invite.created_at,
        email_sent=bool(email_result.get("sent")),
        dev_invite_url=dev_url,
    )


@router.get("/invitations", response_model=List[InvitationResponse])
def list_invitations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """List workspace invitations scoped to the caller's organization."""
    now = datetime.now(timezone.utc)
    invites = (
        db.query(Invitation)
        .options(joinedload(Invitation.role))
        .filter(Invitation.organization_id == ctx.organization_id)
        .order_by(Invitation.created_at.desc(), Invitation.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        InvitationResponse(
            id=inv.id,
            organization_id=inv.organization_id,
            email=inv.email,
            role_id=inv.role_id,
            role_name=inv.role.name.lower() if inv.role else "unknown",
            status=_invitation_status(inv, now),
            expires_at=inv.expires_at,
            accepted_at=inv.accepted_at,
            revoked_at=inv.revoked_at,
            invited_by=inv.invited_by,
            created_at=inv.created_at,
        )
        for inv in invites
    ]


@router.delete("/invitations/{invite_id}", response_model=MessageResponse, response_model_exclude_none=True)
def revoke_invitation(
    invite_id: int,
    request: Request,
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """Revoke a pending invitation inside the caller's organization."""
    invite = (
        db.query(Invitation)
        .filter(
            Invitation.id == invite_id,
            Invitation.organization_id == ctx.organization_id,
        )
        .first()
    )
    if not invite:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invitation not found.",
        )
    if invite.accepted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Accepted invitations cannot be revoked.",
        )
    if invite.revoked_at is None:
        invite.revoked_at = datetime.now(timezone.utc)
        log_auth_event(
            db,
            event_type="auth.invitation.revoked",
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.id,
            target_type="invitation",
            target_id=invite.id,
            request=request,
        )
        db.commit()
    return MessageResponse(message="Invitation revoked successfully.")


@router.post(
    "/invitations/accept",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_accept_invite", max_requests=10, window_seconds=60))],
)
def accept_invitation(
    payload: InvitationAccept,
    request: Request,
    db: Session = Depends(get_db),
):
    """Accept a valid workspace invitation token and create/attach membership."""
    now = datetime.now(timezone.utc)
    token_hash = hash_opaque_token(payload.token)
    invite = (
        db.query(Invitation)
        .options(
            joinedload(Invitation.organization),
            joinedload(Invitation.role),
        )
        .filter(Invitation.token_hash == token_hash)
        .with_for_update()
        .first()
    )
    expires_at = _as_utc(invite.expires_at) if invite else None
    if (
        not invite
        or invite.accepted_at is not None
        or invite.revoked_at is not None
        or expires_at is None
        or expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired invitation token.",
        )

    if not invite.organization or invite.organization.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This workspace is no longer active.",
        )

    if not invite.role or invite.role.name.lower() == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid invitation role.",
        )

    normalized_email = invite.email.strip().lower()
    if _is_demo_email(normalized_email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=DEMO_RESTRICTED_MESSAGE,
        )
    existing_user = (
        db.query(User)
        .filter(func.lower(User.email) == normalized_email)
        .first()
    )

    try:
        if existing_user is not None:
            if existing_user.deleted_at is not None or existing_user.is_active is not True:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Existing account for this email is inactive.",
                )

            if not payload.password or not verify_password(
                payload.password, existing_user.password_hash
            ):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Existing account password is required to accept this invitation.",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            existing_membership = (
                db.query(Membership)
                .filter(
                    Membership.user_id == existing_user.id,
                    Membership.organization_id == invite.organization_id,
                )
                .first()
            )
            if existing_membership:
                if existing_membership.status == "active":
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Account is already an active member of this workspace.",
                    )
                existing_membership.status = "active"
                existing_membership.role_id = invite.role_id
                existing_membership.invited_by = invite.invited_by
            else:
                db.add(
                    Membership(
                        user_id=existing_user.id,
                        organization_id=invite.organization_id,
                        role_id=invite.role_id,
                        status="active",
                        invited_by=invite.invited_by,
                    )
                )

            if existing_user.email_verified_at is None:
                existing_user.email_verified_at = now
            target_user_id = existing_user.id
        else:
            if not payload.username or not payload.full_name or not payload.password:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="username, full_name, and password are required to accept this invitation.",
                )

            username_taken = (
                db.query(User.id)
                .filter(func.lower(User.username) == payload.username)
                .first()
            )
            if username_taken is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Username is already taken.",
                )

            new_user = User(
                username=payload.username,
                email=normalized_email,
                full_name=payload.full_name,
                password_hash=hash_password(payload.password),
                role_id=invite.role_id,
                organization_id=invite.organization_id,
                is_active=True,
                email_verified_at=now,
                token_version=0,
            )
            db.add(new_user)
            db.flush()

            db.add(
                Membership(
                    user_id=new_user.id,
                    organization_id=invite.organization_id,
                    role_id=invite.role_id,
                    status="active",
                    invited_by=invite.invited_by,
                )
            )
            target_user_id = new_user.id

        invite.accepted_at = now
        log_auth_event(
            db,
            event_type="auth.invitation.accepted",
            organization_id=invite.organization_id,
            actor_user_id=target_user_id,
            target_type="invitation",
            target_id=invite.id,
            request=request,
            metadata={"role": invite.role.name.lower()},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to accept invitation due to an existing account conflict.",
        )

    return {
        "message": "Invitation accepted successfully.",
        "email": normalized_email,
        "organization_id": invite.organization_id,
        "organization_name": invite.organization.name,
        "organization_slug": invite.organization.slug,
        "role_name": invite.role.name.lower(),
    }


# ---------------------------------------------------------------------------
# Current User, Members, Roles & Audit Logs
# ---------------------------------------------------------------------------


@router.get("/me", response_model=UserSummary)
def get_me(ctx: AuthContext = Depends(get_current_membership)):
    """Return the authenticated user's profile and active workspace context."""
    return _build_user_summary(
        ctx.user,
        ctx.organization,
        ctx.membership.role,
        is_demo=ctx.is_demo,
    )


@router.get("/admin-only")
def admin_only_route(
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
):
    return {
        "message": "Welcome, Admin!",
        "role": ctx.role_name,
        "organization_id": ctx.organization_id,
    }


@router.get("/users")
def get_org_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    include_inactive: bool = Query(default=False),
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """List users belonging to the caller's organization with eager-loaded roles."""
    query = (
        db.query(Membership)
        .options(
            joinedload(Membership.user),
            joinedload(Membership.role),
        )
        .join(User, Membership.user_id == User.id)
        .filter(
            Membership.organization_id == ctx.organization_id,
            User.deleted_at.is_(None),
        )
    )
    if not include_inactive:
        query = query.filter(
            Membership.status == "active",
            User.is_active.is_(True),
        )

    memberships = (
        query.order_by(Membership.created_at.asc(), Membership.id.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return [
        {
            "id": m.user.id,
            "username": m.user.username,
            "full_name": m.user.full_name,
            "email": m.user.email,
            "role_id": m.role_id,
            "role_name": m.role.name.lower() if m.role else "unknown",
            "membership_status": m.status,
            "is_active": bool(m.user.is_active and m.status == "active"),
            "email_verified": m.user.email_verified_at is not None,
            "last_login_at": m.user.last_login_at,
            "created_at": m.created_at,
        }
        for m in memberships
    ]


@router.get("/roles", response_model=List[RoleResponse])
def get_assignable_roles(
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """Return roles assignable by the caller (non-owner for admins)."""
    roles = db.query(Role).order_by(Role.id.asc()).all()
    if ctx.role_name == "owner":
        return roles
    return [r for r in roles if r.name.lower() in INVITABLE_ROLES]


@router.put("/users/{user_id}", response_model=MessageResponse, response_model_exclude_none=True)
def update_org_user(
    user_id: int,
    payload: AdminUserUpdate,
    request: Request,
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """Update a member's role, active status, or full_name within the caller's org."""
    membership = (
        db.query(Membership)
        .options(
            joinedload(Membership.user),
            joinedload(Membership.role),
        )
        .join(User, Membership.user_id == User.id)
        .filter(
            Membership.user_id == user_id,
            Membership.organization_id == ctx.organization_id,
            User.deleted_at.is_(None),
        )
        .first()
    )
    if not membership or not membership.user or not membership.role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found in this workspace.",
        )

    target_user = membership.user
    current_target_role = membership.role.name.lower()

    if current_target_role == "owner" and ctx.role_name != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a workspace owner can modify another owner.",
        )

    is_self = target_user.id == ctx.user.id
    changes: Dict[str, Any] = {}
    now = datetime.now(timezone.utc)

    if payload.role_id is not None and payload.role_id != membership.role_id:
        if is_self:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot change your own role.",
            )
        new_role = db.query(Role).filter(Role.id == payload.role_id).first()
        if not new_role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specified role does not exist.",
            )
        new_role_name = new_role.name.lower()
        if role_rank(new_role_name) > role_rank(ctx.role_name):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot assign a role higher than your own.",
            )
        if new_role_name == "owner" and ctx.role_name != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only a workspace owner can assign the owner role.",
            )

        if current_target_role == "owner" and new_role_name != "owner":
            if _count_active_members_with_roles(db, ctx.organization_id, {"owner"}) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot demote the last active owner of this workspace.",
                )
        if current_target_role in ADMIN_ROLES and new_role_name not in ADMIN_ROLES:
            if (
                _count_active_members_with_roles(db, ctx.organization_id, set(ADMIN_ROLES))
                <= 1
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot demote the last active administrator of this workspace.",
                )

        other_active = (
            db.query(Membership.id)
            .filter(
                Membership.user_id == target_user.id,
                Membership.organization_id != ctx.organization_id,
                Membership.status == "active",
            )
            .first()
        )
        membership.role_id = new_role.id
        # Do not overwrite legacy global role_id when user belongs to other active orgs.
        if target_user.organization_id == ctx.organization_id and other_active is None:
            target_user.role_id = new_role.id
        changes["role"] = new_role_name

    if payload.full_name is not None:
        if not is_self:
            other_memberships = (
                db.query(Membership.id)
                .filter(
                    Membership.user_id == target_user.id,
                    Membership.organization_id != ctx.organization_id,
                    Membership.status == "active",
                )
                .first()
            )
            if other_memberships is not None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot modify full_name for a user who belongs to multiple active workspaces.",
                )
        target_user.full_name = payload.full_name
        changes["full_name_updated"] = True

    if payload.is_active is not None:
        if payload.is_active is False:
            if is_self:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="You cannot deactivate your own account.",
                )
            if (
                current_target_role == "owner"
                and membership.status == "active"
                and _count_active_members_with_roles(db, ctx.organization_id, {"owner"}) <= 1
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot deactivate the last active owner of this workspace.",
                )
            if (
                current_target_role in ADMIN_ROLES
                and membership.status == "active"
                and _count_active_members_with_roles(
                    db, ctx.organization_id, set(ADMIN_ROLES)
                )
                <= 1
            ):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot deactivate the last active administrator of this workspace.",
                )

            membership.status = "inactive"
            # Revoke only refresh tokens scoped to THIS organization first.
            _revoke_user_org_tokens(db, target_user.id, ctx.organization_id, now)

            other_active = (
                db.query(Membership.id)
                .filter(
                    Membership.user_id == target_user.id,
                    Membership.organization_id != ctx.organization_id,
                    Membership.status == "active",
                )
                .first()
            )
            if other_active is None:
                target_user.is_active = False
                target_user.token_version = (target_user.token_version or 0) + 1
            changes["is_active"] = False
        else:
            membership.status = "active"
            other_active = (
                db.query(Membership.id)
                .filter(
                    Membership.user_id == target_user.id,
                    Membership.organization_id != ctx.organization_id,
                    Membership.status == "active",
                )
                .first()
            )
            # Only restore global is_active when target has no active memberships elsewhere.
            if other_active is None:
                target_user.is_active = True
            changes["is_active"] = True

    log_auth_event(
        db,
        event_type="auth.user.updated",
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        target_type="user",
        target_id=target_user.id,
        request=request,
        metadata=changes or {"noop": True},
    )
    db.commit()
    return MessageResponse(message="User updated successfully.")


@router.delete("/users/{user_id}", response_model=MessageResponse, response_model_exclude_none=True)
def deactivate_org_user(
    user_id: int,
    request: Request,
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """Soft-deactivate a user's membership inside the caller's organization."""
    if ctx.user.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account.",
        )

    membership = (
        db.query(Membership)
        .options(
            joinedload(Membership.user),
            joinedload(Membership.role),
        )
        .join(User, Membership.user_id == User.id)
        .filter(
            Membership.user_id == user_id,
            Membership.organization_id == ctx.organization_id,
            User.deleted_at.is_(None),
        )
        .first()
    )
    if not membership or not membership.user or not membership.role:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found in this workspace.",
        )

    target_role = membership.role.name.lower()
    if target_role == "owner" and ctx.role_name != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a workspace owner can deactivate another owner.",
        )

    if membership.status == "active":
        if (
            target_role == "owner"
            and _count_active_members_with_roles(db, ctx.organization_id, {"owner"}) <= 1
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate the last active owner of this workspace.",
            )
        if (
            target_role in ADMIN_ROLES
            and _count_active_members_with_roles(db, ctx.organization_id, set(ADMIN_ROLES))
            <= 1
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate the last active administrator of this workspace.",
            )

    now = datetime.now(timezone.utc)
    target_user = membership.user
    membership.status = "inactive"
    # Revoke only refresh tokens scoped to THIS organization first.
    _revoke_user_org_tokens(db, target_user.id, ctx.organization_id, now)

    other_active = (
        db.query(Membership.id)
        .filter(
            Membership.user_id == target_user.id,
            Membership.organization_id != ctx.organization_id,
            Membership.status == "active",
        )
        .first()
    )
    if other_active is None:
        target_user.is_active = False
        target_user.token_version = (target_user.token_version or 0) + 1

    log_auth_event(
        db,
        event_type="auth.user.deactivated",
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.id,
        target_type="user",
        target_id=target_user.id,
        request=request,
    )
    db.commit()
    return MessageResponse(message="User deactivated successfully.")


@router.get("/audit-logs", response_model=List[AuditLogResponse])
def list_audit_logs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    event_type: Optional[str] = Query(default=None, max_length=100),
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
):
    """Return paginated security/auth audit logs scoped to the caller's organization."""
    query = (
        db.query(AuditLog)
        .options(joinedload(AuditLog.actor))
        .filter(AuditLog.organization_id == ctx.organization_id)
    )
    if event_type:
        query = query.filter(AuditLog.event_type == event_type.strip())

    logs = (
        query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    results: List[AuditLogResponse] = []
    for entry in logs:
        parsed_meta: Optional[Dict[str, Any]] = None
        if entry.metadata_json:
            try:
                loaded = json.loads(entry.metadata_json)
                if isinstance(loaded, dict):
                    parsed_meta = loaded
            except json.JSONDecodeError:
                parsed_meta = None

        results.append(
            AuditLogResponse(
                id=entry.id,
                organization_id=entry.organization_id,
                actor_user_id=entry.actor_user_id,
                actor_email=entry.actor.email if entry.actor else None,
                event_type=entry.event_type,
                target_type=entry.target_type,
                target_id=entry.target_id,
                ip_address=entry.ip_address,
                metadata=parsed_meta,
                created_at=entry.created_at,
            )
        )
    return results
