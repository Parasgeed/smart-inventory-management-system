from sqlalchemy import Column, Integer, String, ForeignKey

from app.database.database import Base


class SystemSetting(Base):
    __tablename__ = "system_settings"

    organization_id = Column(
        Integer,
        ForeignKey("organizations.id"),
        primary_key=True,
        nullable=False,
        index=True,
    )
    key = Column(String, primary_key=True, index=True)
    value = Column(String, nullable=True)
    description = Column(String, nullable=True)
