from fastapi import HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone

from app.config.settings import settings
from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.parking_slot import ParkingSlot
from app.models.user import User



def check_slot_available(
    db: Session,
    slot_id:int,
    start_time,
    end_time
):

    slot = (
        db.query(ParkingSlot)
        .filter(
            ParkingSlot.id == slot_id
        )
        .first()
    )


    if not slot:

        raise HTTPException(
            status_code=404,
            detail="Parking slot not found"
        )


    existing_booking = (
        db.query(Booking)
        .filter(
            Booking.slot_id == slot_id,
            Booking.status.in_(("PENDING", "ACTIVE", "BOOKED")),
            Booking.start_time < end_time,
            Booking.end_time > start_time
        )
        .first()
    )


    if existing_booking:

        raise HTTPException(
            status_code=400,
            detail="Parking slot already booked"
        )

    return True

def update_slot_status(
    db:Session,
    slot_id:int,
    status:str,
    commit: bool = True
):

    slot = (
        db.query(ParkingSlot)
        .filter(
            ParkingSlot.id == slot_id
        )
        .first()
    )


    if not slot:

        raise HTTPException(
            status_code=404,
            detail="Slot not found"
        )


    slot.status=status

    if commit:
        db.commit()


    return slot


def ensure_user_can_create_booking(db: Session, user: User) -> None:
    now = datetime.now(timezone.utc)
    blocked_until = user.booking_blocked_until
    if blocked_until and blocked_until.tzinfo is None:
        blocked_until = blocked_until.replace(tzinfo=timezone.utc)
    if blocked_until and blocked_until > now:
        raise HTTPException(
            status_code=403,
            detail="Booking is temporarily blocked after repeated no-shows",
        )

    pending_count = (
        db.query(Booking)
        .filter(Booking.user_id == user.id, Booking.status == "PENDING")
        .count()
    )
    if pending_count >= settings.MAX_PENDING_BOOKINGS:
        raise HTTPException(
            status_code=409,
            detail="Maximum pending booking limit reached",
        )


def expire_no_show_bookings(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=settings.NO_SHOW_GRACE_MINUTES)
    bookings = (
        db.query(Booking)
        .filter(Booking.status == "PENDING", Booking.start_time <= cutoff)
        .all()
    )

    for booking in bookings:
        booking.status = "EXPIRED"
        booking.payment_status = "PARTIALLY_CAPTURED"
        booking.refund_amount = booking.hold_amount / 2
        booking.cancellation_reason = "NO_SHOW"
        booking.expired_at = now
        booking.slot.status = "AVAILABLE"
        if booking.qr_code:
            booking.qr_code.status = "EXPIRED"
        db.add(
            AuditLog(
                entity_type="BOOKING",
                entity_id=booking.id,
                action="NO_SHOW_EXPIRED",
                previous_status="PENDING",
                next_status="EXPIRED",
            )
        )

    if not bookings:
        return 0

    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for user_id in {booking.user_id for booking in bookings}:
        expired_count = (
            db.query(Booking)
            .filter(
                Booking.user_id == user_id,
                Booking.status == "EXPIRED",
                Booking.expired_at >= day_start,
            )
            .count()
        )
        if expired_count >= 3:
            user = db.get(User, user_id)
            if user:
                user.booking_blocked_until = now + timedelta(
                    hours=settings.BOOKING_BLOCK_HOURS
                )
    db.commit()
    return len(bookings)
