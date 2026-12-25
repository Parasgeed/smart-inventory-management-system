"""Organization-scoped system settings routes."""

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership
from app.auth.permissions import require_roles
from app.database.database import get_db
from app.models.system_setting_model import SystemSetting
from app.schemas.setting_schema import SettingUpdate

router = APIRouter(
    prefix="/settings",
    tags=["Settings"],
)

PUBLIC_SETTING_KEYS = frozenset(
    {
        "org_name",
        "company_name",
        "currency",
        "currency_symbol",
        "tax_rate",
        "default_tax_rate",
        "date_format",
        "timezone",
    }
)


@router.get("/public")
def get_public_settings(
    ctx: AuthContext = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> Dict[str, str | None]:
    """Return safe UI settings scoped to the authenticated user's organization."""
    rows = (
        db.query(SystemSetting)
        .filter(
            SystemSetting.organization_id == ctx.organization_id,
            SystemSetting.key.in_(PUBLIC_SETTING_KEYS),
        )
        .all()
    )
    result: Dict[str, str | None] = {s.key: s.value for s in rows}
    result.setdefault("org_name", ctx.organization.name)
    return result


@router.get("/")
def get_all_settings(
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, str | None]:
    """Return all settings scoped strictly to the caller's organization (owner/admin)."""
    settings = (
        db.query(SystemSetting)
        .filter(SystemSetting.organization_id == ctx.organization_id)
        .all()
    )
    return {s.key: s.value for s in settings}


@router.put("/")
def update_settings(
    update_data: SettingUpdate,
    ctx: AuthContext = Depends(require_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> Dict[str, str | None]:
    """Upsert settings strictly within the caller's organization (owner/admin)."""
    for raw_key, value in update_data.settings.items():
        key = raw_key.strip()
        if not key or len(key) > 100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Setting keys must be between 1 and 100 characters.",
            )
        setting = (
            db.query(SystemSetting)
            .filter(
                SystemSetting.organization_id == ctx.organization_id,
                SystemSetting.key == key,
            )
            .first()
        )
        if setting:
            setting.value = value
        else:
            db.add(
                SystemSetting(
                    organization_id=ctx.organization_id,
                    key=key,
                    value=value,
                )
            )

    db.commit()

    updated_settings = (
        db.query(SystemSetting)
        .filter(SystemSetting.organization_id == ctx.organization_id)
        .all()
    )
    return {s.key: s.value for s in updated_settings}
