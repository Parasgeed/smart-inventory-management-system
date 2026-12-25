from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from app.database.database import Base


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("organization_id", "email", name="uq_suppliers_org_email"),
        UniqueConstraint("organization_id", "phone", name="uq_suppliers_org_phone"),
        UniqueConstraint("organization_id", "gst_number", name="uq_suppliers_org_gst_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False, index=True)
    email = Column(String(255))
    phone = Column(String(20), nullable=False)
    address = Column(String(500), nullable=True)
    gst_number = Column(String(50), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    products = relationship(
        "Product",
        back_populates="supplier",
    )

    purchases = relationship(
        "Purchase",
        back_populates="supplier",
    )
