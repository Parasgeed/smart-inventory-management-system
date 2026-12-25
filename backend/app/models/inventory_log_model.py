from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Index,
)

from app.database.database import Base


class InventoryLog(Base):
    __tablename__ = "inventory_logs"
    __table_args__ = (
        Index("ix_inventory_logs_org_timestamp", "organization_id", "timestamp"),
    )

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )

    product_id = Column(
        Integer,
        ForeignKey("products.id"),
        nullable=False,
    )

    # Who triggered this stock movement. Nullable so rows created before
    # this column was added are preserved without requiring a backfill.
    performed_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    change_type = Column(String(50), nullable=False)

    reference_type = Column(String(50))

    reference_id = Column(Integer)

    quantity_changed = Column(Integer, nullable=False)

    previous_quantity = Column(Integer, nullable=False)

    new_quantity = Column(Integer, nullable=False)

    timestamp = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
