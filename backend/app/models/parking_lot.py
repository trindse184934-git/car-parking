from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.base import Base



class ParkingLot(Base):

    __tablename__ = "parking_lots"


    id = Column(
        Integer,
        primary_key=True,
        index=True
    )


    name = Column(
        String,
        nullable=False
    )


    location = Column(
        String,
        nullable=False
    )


    total_slots = Column(
        Integer,
        nullable=False
    )


    status = Column(
        String,
        default="ACTIVE"
    )


    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


    slots = relationship(
        "ParkingSlot",
        back_populates="lot",
        cascade="all, delete"
    )