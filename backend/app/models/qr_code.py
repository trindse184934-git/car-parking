from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime
)

from sqlalchemy.sql import func
from app.database.base import Base
from sqlalchemy.orm import relationship

class QRCode(Base):

    __tablename__ = "qr_codes"


    id = Column(
        Integer,
        primary_key=True,
        index=True
    )


    booking_id = Column(
        Integer,
        ForeignKey(
            "bookings.id"
        ),
        nullable=False
    )


    qr_token = Column(
        String,
        unique=True,
        nullable=False
    )


    qr_image = Column(
        String,
        nullable=False
    )


    status = Column(
        String,
        default="PENDING",
        nullable=False
    )

    expires_at = Column(DateTime(timezone=True), nullable=True)

    version = Column(Integer, nullable=False, default=1)


    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    booking = relationship(
        "Booking",
        back_populates="qr_code",
        cascade="all, delete"
    )
