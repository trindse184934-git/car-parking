from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.base import Base


class SlotObservation(Base):
    __tablename__ = "slot_observations"

    id = Column(Integer, primary_key=True, index=True)
    slot_id = Column(Integer, ForeignKey("parking_slots.id"), nullable=False)
    image_key = Column(String, nullable=True)
    occupied = Column(Boolean, nullable=False)
    confidence = Column(Numeric(5, 4), nullable=True)
    observed_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    slot = relationship("ParkingSlot", back_populates="observations")
