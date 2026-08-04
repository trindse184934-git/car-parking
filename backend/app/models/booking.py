from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    Numeric,
)

from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.database.base import Base


class Booking(Base):

    __tablename__ = "bookings"


    id = Column(
        Integer,
        primary_key=True,
        index=True
    )


    user_id = Column(
        Integer,
        ForeignKey(
            "users.id"
        ),
        nullable=False
    )


    slot_id = Column(
        Integer,
        ForeignKey(
            "parking_slots.id"
        ),
        nullable=False
    )


    start_time = Column(
        DateTime(timezone=True),
        nullable=False
    )


    end_time = Column(
        DateTime(timezone=True),
        nullable=False
    )


    status = Column(
        String,
        default="PENDING",
        nullable=False
    )


    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    expired_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    hold_amount = Column(Numeric(12, 2), nullable=False, default=0)
    refund_amount = Column(Numeric(12, 2), nullable=False, default=0)
    payment_status = Column(String, nullable=False, default="HELD")
    cancellation_reason = Column(String, nullable=True)


    # Relationship

    user = relationship(
        "User",
        back_populates="bookings"
    )


    slot = relationship(
        "ParkingSlot",
        back_populates="bookings"
    )

    qr_code = relationship(
        "QRCode",
        back_populates="booking",
        uselist=False
    )

    vehicle_id = Column(
    Integer,
    ForeignKey("vehicles.id"),
    nullable=True
    )

    vehicle = relationship(
    "Vehicle",
    back_populates="bookings"
    )

    parking_session = relationship(
        "ParkingSession",
        back_populates="booking",
        uselist=False,
    )
