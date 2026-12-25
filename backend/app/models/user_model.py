from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    func,
)
from sqlalchemy.sql import expression
from sqlalchemy.orm import relationship

from app.database.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(30), unique=True, nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)

    # Kept for backward compatibility during transition; Membership is the source of truth
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)
    # Primary/active organization shortcut; Membership is the source of truth
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=expression.true(),
    )
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    password_changed_at = Column(DateTime(timezone=True), nullable=True)
    failed_login_attempts = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    locked_until = Column(DateTime(timezone=True), nullable=True)
    token_version = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        Index("ix_users_email_lower", func.lower(email), unique=True),
        Index("ix_users_username_lower", func.lower(username), unique=True),
    )

    role = relationship("Role")
    organization = relationship("Organization", foreign_keys=[organization_id])
    memberships = relationship(
        "Membership",
        foreign_keys="Membership.user_id",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    purchases = relationship(
        "Purchase",
        back_populates="user",
    )

    sales = relationship(
        "SalesOrder",
        back_populates="user",
    )
