from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.models.booking import Booking
from app.models.parking_lot import ParkingLot
from app.models.parking_slot import ParkingSlot
from app.models.qr_code import QRCode
from app.models.user import User
from app.services.booking_service import (
    ensure_user_can_create_booking,
    expire_no_show_bookings,
)


def test_user_cannot_have_more_than_two_pending_bookings(db):
    user = User(email="driver@example.com", password="hash", role="USER")
    lot = ParkingLot(name="Workshop lot", location="Gate A", total_slots=2)
    db.add_all([user, lot])
    db.flush()
    for number in ("A1", "A2"):
        slot = ParkingSlot(lot_id=lot.id, slot_number=number, status="RESERVED")
        db.add(slot)
        db.flush()
        db.add(
            Booking(
                user_id=user.id,
                slot_id=slot.id,
                start_time=datetime.now(timezone.utc),
                end_time=datetime.now(timezone.utc) + timedelta(hours=1),
                status="PENDING",
            )
        )
    db.commit()

    with pytest.raises(HTTPException) as error:
        ensure_user_can_create_booking(db, user)

    assert error.value.status_code == 409


def test_three_no_shows_block_new_booking_for_twenty_four_hours(db):
    now = datetime.now(timezone.utc)
    user = User(email="driver@example.com", password="hash", role="USER")
    lot = ParkingLot(name="Workshop lot", location="Gate A", total_slots=3)
    db.add_all([user, lot])
    db.flush()
    for number in ("A1", "A2", "A3"):
        slot = ParkingSlot(lot_id=lot.id, slot_number=number, status="RESERVED")
        booking = Booking(
            user_id=user.id,
            slot=slot,
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(hours=1),
            status="PENDING",
        )
        qr = QRCode(
            booking=booking,
            qr_token=f"no-show-{number}",
            qr_image=f"qrs/{number}.png",
            status="PENDING",
        )
        db.add_all([slot, booking, qr])
    db.commit()

    assert expire_no_show_bookings(db, now=now) == 3

    db.refresh(user)
    blocked_until = user.booking_blocked_until
    if blocked_until.tzinfo is None:
        blocked_until = blocked_until.replace(tzinfo=timezone.utc)
    assert blocked_until > now
    with pytest.raises(HTTPException) as error:
        ensure_user_can_create_booking(db, user)
    assert error.value.status_code == 403
