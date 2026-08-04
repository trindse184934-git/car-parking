from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base


class ParkingSession(Base):
    __tablename__ = "parking_sessions"

    id = Column(Integer, primary_key=True, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, unique=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    slot_id = Column(Integer, ForeignKey("parking_slots.id"), nullable=False)
    entry_plate_number = Column(String, nullable=False)
    exit_plate_number = Column(String, nullable=True)
    entry_image_key = Column(String, nullable=True)
    exit_image_key = Column(String, nullable=True)
    entry_confidence = Column(Numeric(5, 4), nullable=True)
    exit_confidence = Column(Numeric(5, 4), nullable=True)
    status = Column(String, nullable=False, default="ACTIVE")
    match_result = Column(String, nullable=True)
    override_reason = Column(String, nullable=True)
    entry_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    exit_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    booking = relationship("Booking", back_populates="parking_session")
    user = relationship("User", back_populates="parking_sessions")
    slot = relationship("ParkingSlot", back_populates="parking_sessions")
    fee_summary = relationship("FeeSummary", back_populates="parking_session", uselist=False)

    @property
    def latest_slot_observation(self):
        if not self.slot or not self.slot.observations:
            return None
        return max(self.slot.observations, key=lambda observation: observation.id or 0)
