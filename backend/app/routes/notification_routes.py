from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership
from app.database.database import get_db
from app.models.notification_model import Notification
from app.schemas.notification_schema import NotificationOut

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/", response_model=List[NotificationOut])
def get_user_notifications(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    """Get notifications for the authenticated user within their active organization."""
    return (
        db.query(Notification)
        .filter(
            Notification.organization_id == ctx.organization_id,
            Notification.user_id == ctx.user.id,
        )
        .order_by(Notification.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.put("/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    """Mark all unread notifications for the current user in this org as read."""
    db.query(Notification).filter(
        Notification.organization_id == ctx.organization_id,
        Notification.user_id == ctx.user.id,
        Notification.is_read.is_(False),
    ).update({"is_read": True}, synchronize_session=False)

    db.commit()
    return {"message": "All notifications marked as read"}


@router.put("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    """Mark a specific notification as read (scoped to org and user)."""
    notification = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.organization_id == ctx.organization_id,
            Notification.user_id == ctx.user.id,
        )
        .first()
    )

    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")

    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification
