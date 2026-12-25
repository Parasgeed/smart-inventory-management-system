from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
)
from sqlalchemy.orm import relationship

from app.database.database import Base


class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )

    package_id = Column(
        Integer,
        ForeignKey("packages.id"),
        nullable=False,
    )

    tracking_number = Column(String(100), nullable=False)
    courier = Column(String(100), nullable=False)

    shipped_date = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    package = relationship(
        "Package",
        back_populates="shipments",
    )
