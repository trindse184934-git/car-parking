from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.orm import relationship

from app.database.base import Base



class User(Base):

    __tablename__ = "users"



    id = Column(
        Integer,
        primary_key=True,
        index=True
    )


    email = Column(
        String,
        unique=True,
        nullable=False
    )


    password = Column(
        String,
        nullable=False
    )


    role = Column(
        String,
        default="USER"
    )


    status = Column(
        String,
        default="ACTIVE"
    )

    cognito_sub = Column(String, unique=True, nullable=True)

    booking_blocked_until = Column(DateTime(timezone=True), nullable=True)


    # Relationship with Booking

    bookings = relationship(
        "Booking",
        back_populates="user"
    )

    vehicles = relationship(
    "Vehicle",
    back_populates="user",
    cascade="all, delete"
    )

    parking_sessions = relationship(
        "ParkingSession",
        back_populates="user",
    )
