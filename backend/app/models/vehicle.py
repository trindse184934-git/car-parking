from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime
)

from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.base import Base


class Vehicle(Base):

    __tablename__ = "vehicles"


    id = Column(
        Integer,
        primary_key=True,
        index=True
    )


    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )


    # Biển số do nhân viên cổng nhập sau khi chụp ảnh.
    plate_number = Column(
        String,
        unique=True,
        nullable=True
    )


    vehicle_type = Column(
        String,
        default="CAR"
    )


    color = Column(
        String,
        nullable=True
    )


    brand = Column(
        String,
        nullable=True
    )


    image_path = Column(
        String,
        nullable=True
    )


    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


    user = relationship(
        "User",
        back_populates="vehicles"
    )


    bookings = relationship(
        "Booking",
        back_populates="vehicle"
    )
