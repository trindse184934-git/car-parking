from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.booking import Booking
from app.models.parking_slot import ParkingSlot
from app.models.qr_code import QRCode
from app.models.user import User
from app.schemas.booking import BookingCreate
from app.schemas.parking import ParkingLotCreate
from app.services.booking_service import check_slot_available
from app.services.parking_service import create_new_parking_lot
from app.repositories.booking_repository import cancel_booking
from app.repositories.booking_repository import create_booking
from app.config.settings import settings


def test_parking_lot_creation_creates_available_slots_in_one_service_call(db):
    lot = create_new_parking_lot(
        db,
        ParkingLotCreate(name="Main lot", location="Gate A", total_slots=2),
    )

    slots = db.query(ParkingSlot).filter(ParkingSlot.lot_id == lot.id).all()

    assert [slot.slot_number for slot in slots] == ["A1", "A2"]
    assert {slot.status for slot in slots} == {"AVAILABLE"}


def test_booking_requires_an_end_time_after_start_time():
    now = datetime.now(timezone.utc)

    with pytest.raises(ValidationError):
        BookingCreate(
            slot_id=1,
            start_time=now,
            end_time=now,
        )


def test_booked_slot_rejects_overlapping_booking(db):
    lot = create_new_parking_lot(
        db,
        ParkingLotCreate(name="Main lot", location="Gate A", total_slots=1),
    )
    user = User(email="user@example.com", password="hash", role="USER")
    db.add(user)
    db.commit()

    start = datetime.now(timezone.utc)
    db.add(
        Booking(
            user_id=user.id,
            slot_id=lot.slots[0].id,
            start_time=start,
            end_time=start + timedelta(hours=1),
            status="BOOKED",
        )
    )
    db.commit()

    with pytest.raises(HTTPException) as error:
        check_slot_available(
            db,
            lot.slots[0].id,
            start + timedelta(minutes=30),
            start + timedelta(hours=2),
        )

    assert error.value.status_code == 400


def test_cancelling_booking_disables_its_qr_code(db):
    lot = create_new_parking_lot(
        db,
        ParkingLotCreate(name="Main lot", location="Gate A", total_slots=1),
    )
    user = User(email="user@example.com", password="hash", role="USER")
    db.add(user)
    db.commit()
    now = datetime.now(timezone.utc)
    booking = Booking(
        user_id=user.id,
        slot_id=lot.slots[0].id,
        start_time=now,
        end_time=now + timedelta(hours=1),
        status="BOOKED",
    )
    db.add(booking)
    db.flush()
    qr = QRCode(
        booking_id=booking.id,
        qr_token="test-token",
        qr_image="static/qrcodes/test-token.png",
        status="ACTIVE",
    )
    db.add(qr)
    db.commit()

    cancel_booking(db, booking)

    assert booking.status == "CANCELLED"
    assert qr.status == "CANCELLED"


def test_booking_records_simulated_hold_when_created(db):
    lot = create_new_parking_lot(
        db,
        ParkingLotCreate(name="Workshop", location="Gate", total_slots=1),
    )
    user = User(email="hold@example.com", password="hash", role="USER")
    db.add(user)
    db.commit()
    now = datetime.now(timezone.utc)

    booking = create_booking(
        db,
        user.id,
        BookingCreate(slot_id=lot.slots[0].id, start_time=now, end_time=now + timedelta(hours=1)),
    )

    assert booking.hold_amount == settings.SIMULATED_HOLD_AMOUNT
    assert booking.payment_status == "HELD"
