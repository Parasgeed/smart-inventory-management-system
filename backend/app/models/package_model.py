from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database.database import Base


class Package(Base):
    __tablename__ = "packages"
    __table_args__ = (
        UniqueConstraint("organization_id", "package_number", name="uq_packages_org_number"),
    )

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )

    sales_order_id = Column(
        Integer,
        ForeignKey("sales_orders.id"),
        nullable=False,
    )

    package_number = Column(String(50), nullable=False)
    status = Column(String(30), default="PACKED", nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    sales_order = relationship(
        "SalesOrder",
        back_populates="packages",
    )

    shipments = relationship(
        "Shipment",
        back_populates="package",
        cascade="all, delete-orphan",
    )
