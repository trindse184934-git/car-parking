from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.sql import func

from app.database.base import Base


class GateEvent(Base):
    __tablename__ = "gate_events"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String, nullable=False, unique=True, index=True)
    event_type = Column(String, nullable=False)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=True)
    parking_session_id = Column(Integer, ForeignKey("parking_sessions.id"), nullable=True)
    status = Column(String, nullable=False, default="PROCESSED")
    camera_id = Column(String, nullable=True)
    image_key = Column(String, nullable=True)
    plate_number = Column(String, nullable=True)
    confidence = Column(Numeric(5, 4), nullable=True)
    decision = Column(String, nullable=True)
    failure_reason = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
