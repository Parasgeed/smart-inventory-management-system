from sqlalchemy.orm import Session

from app.models.membership_model import Membership
from app.models.notification_model import Notification
from app.models.user_model import User


def create_notification_for_all_users(
    db: Session,
    type: str,
    title: str,
    message: str,
    organization_id: int,
    reference_id: int | None = None,
) -> None:
    """Create a notification for all active members within a single organization."""
    member_user_ids = (
        db.query(Membership.user_id)
        .join(User, Membership.user_id == User.id)
        .filter(
            Membership.organization_id == organization_id,
            Membership.status == "active",
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
        .all()
    )

    notifications = [
        Notification(
            organization_id=organization_id,
            user_id=user_id,
            type=type,
            title=title,
            message=message,
            reference_id=reference_id,
        )
        for (user_id,) in member_user_ids
    ]

    if notifications:
        db.add_all(notifications)
        # Flush to DB (caller owns the transaction commit boundary)
        db.flush()
