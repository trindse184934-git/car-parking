from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    Boolean,
)

from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.base import Base


class ParkingSlot(Base):

    __tablename__ = "parking_slots"


    id = Column(
        Integer,
        primary_key=True,
        index=True
    )


    lot_id = Column(
        Integer,
        ForeignKey(
            "parking_lots.id"
        ),
        nullable=False
    )


    slot_number = Column(
        String,
        nullable=False
    )


    slot_type = Column(
        String,
        default="CAR"
    )


    status = Column(
        String,
        default="AVAILABLE"
    )

    monitored = Column(Boolean, nullable=False, default=False)


    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


    lot = relationship(
        "ParkingLot",
        back_populates="slots"
    )


    bookings = relationship(
        "Booking",
        back_populates="slot",
        cascade="all, delete"
    )

    parking_sessions = relationship(
        "ParkingSession",
        back_populates="slot",
    )

    observations = relationship(
        "SlotObservation",
        back_populates="slot",
    )
