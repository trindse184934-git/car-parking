from sqlalchemy import Column, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship

from app.database.base import Base


class FeeSummary(Base):
    __tablename__ = "fee_summaries"

    id = Column(Integer, primary_key=True, index=True)
    parking_session_id = Column(
        Integer,
        ForeignKey("parking_sessions.id"),
        nullable=False,
        unique=True,
    )
    hold_amount = Column(Numeric(12, 2), nullable=False, default=0)
    final_fee = Column(Numeric(12, 2), nullable=False, default=0)
    refund_amount = Column(Numeric(12, 2), nullable=False, default=0)
    additional_amount = Column(Numeric(12, 2), nullable=False, default=0)
    currency = Column(String, nullable=False, default="VND")
    status = Column(String, nullable=False, default="SIMULATED")

    parking_session = relationship("ParkingSession", back_populates="fee_summary")
