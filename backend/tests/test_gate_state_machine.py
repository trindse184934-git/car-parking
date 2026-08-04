from datetime import datetime, timedelta, timezone

from app.models.booking import Booking
from app.models.fee_summary import FeeSummary
from app.models.gate_event import GateEvent
from app.models.audit_log import AuditLog
from app.models.parking_slot import ParkingSlot
from app.models.qr_code import QRCode
from app.models.user import User
from app.models.parking_lot import ParkingLot
from app.services.gate_service import check_in, check_out, get_checkout_preview, override_checkout


def create_pending_booking(db):
    lot = ParkingLot(name="Workshop lot", location="Gate A", total_slots=1)
    slot = ParkingSlot(lot=lot, slot_number="A1", status="RESERVED")
    user = User(email="driver@example.com", password="hash", role="USER")
    booking = Booking(
        user=user,
        slot=slot,
        start_time=datetime.now(timezone.utc),
        end_time=datetime.now(timezone.utc) + timedelta(hours=2),
        status="PENDING",
    )
    qr = QRCode(
        booking=booking,
        qr_token="pending-qr",
        qr_image="qrs/pending.png",
        status="PENDING",
    )
    db.add_all([lot, slot, user, booking, qr])
    db.commit()
    return booking, qr


def test_gate_check_in_and_check_out_follow_the_workshop_state_machine(db):
    booking, _ = create_pending_booking(db)

    active_session = check_in(
        db,
        qr_token="pending-qr",
        plate_number="51A-123.45",
        event_id="entry-001",
        image_key="plates/entry.jpg",
    )

    assert active_session.status == "ACTIVE"
    assert active_session.entry_plate_number == "51A12345"
    assert booking.status == "ACTIVE"
    assert booking.qr_code.status == "ACTIVE"
    assert booking.slot.status == "OCCUPIED"

    preview = get_checkout_preview(db, "pending-qr")
    assert preview.id == active_session.id
    assert preview.entry_plate_number == "51A12345"
    assert preview.entry_image_key == "plates/entry.jpg"

    replayed_session = check_in(
        db,
        qr_token="pending-qr",
        plate_number="51A-123.45",
        event_id="entry-001",
    )
    assert replayed_session.id == active_session.id

    closed_session = check_out(
        db,
        qr_token="pending-qr",
        event_id="exit-001",
        confirmed=True,
        plate_number="51A-123.45",
        image_key="plates/exit.jpg",
    )

    fee = db.query(FeeSummary).filter(FeeSummary.parking_session_id == closed_session.id).one()
    assert closed_session.status == "CLOSED"
    assert booking.status == "CLOSED"
    assert booking.qr_code.status == "CLOSED"
    assert booking.slot.status == "AVAILABLE"
    assert closed_session.exit_plate_number == "51A12345"
    assert closed_session.exit_image_key == "plates/exit.jpg"
    assert closed_session.match_result == "MATCHED"
    assert fee.final_fee == 10000
    assert db.query(GateEvent).count() == 2


def test_gate_check_out_plate_mismatch_requires_admin_review(db):
    booking, _ = create_pending_booking(db)
    session = check_in(
        db,
        qr_token="pending-qr",
        plate_number="51A12345",
        event_id="entry-001",
        image_key="plates/entry.jpg",
    )

    reviewed_session = check_out(
        db,
        qr_token="pending-qr",
        event_id="exit-mismatch-001",
        confirmed=True,
        plate_number="30F-999.99",
        image_key="plates/exit-mismatch.jpg",
    )

    assert reviewed_session.id == session.id
    assert reviewed_session.status == "REVIEW_REQUIRED"
    assert reviewed_session.match_result == "MISMATCH"
    assert reviewed_session.exit_plate_number == "30F99999"
    assert reviewed_session.exit_image_key == "plates/exit-mismatch.jpg"
    assert booking.status == "ACTIVE"
    assert booking.slot.status == "OCCUPIED"
    assert db.query(FeeSummary).filter(FeeSummary.parking_session_id == session.id).count() == 0
    event = db.query(GateEvent).filter(GateEvent.event_id == "exit-mismatch-001").one()
    assert event.decision == "REVIEW_REQUIRED"
    assert event.image_key == "plates/exit-mismatch.jpg"


def test_gate_check_out_denial_keeps_the_session_active(db):
    booking, _ = create_pending_booking(db)
    session = check_in(
        db,
        qr_token="pending-qr",
        plate_number="51A12345",
        event_id="entry-001",
    )

    denied_session = check_out(
        db,
        qr_token="pending-qr",
        event_id="exit-denied-001",
        confirmed=False,
    )

    db.refresh(session)
    assert denied_session.status == "ACTIVE"
    assert booking.status == "ACTIVE"
    assert booking.slot.status == "OCCUPIED"
    denied_event = db.query(GateEvent).filter(GateEvent.event_id == "exit-denied-001").one()
    assert denied_event.decision == "DENIED"


def test_admin_override_closes_a_review_required_session(db):
    _, _ = create_pending_booking(db)
    session = check_in(
        db,
        qr_token="pending-qr",
        plate_number="51A12345",
        event_id="entry-001",
    )
    session.status = "REVIEW_REQUIRED"
    session.match_result = "MISMATCH"
    session.exit_plate_number = "30F99999"
    db.commit()
    admin = User(email="admin@example.com", password="hash", role="ADMIN")
    db.add(admin)
    db.commit()

    closed_session = override_checkout(
        db,
        session_id=session.id,
        admin_user_id=admin.id,
        reason="Guard verified the driver identity",
        corrected_plate_number="51A-123.45",
    )

    assert closed_session.status == "CLOSED"
    assert closed_session.match_result == "OVERRIDDEN"
    assert closed_session.exit_plate_number == "51A12345"
    assert closed_session.booking.slot.status == "AVAILABLE"
    assert db.query(FeeSummary).filter(FeeSummary.parking_session_id == session.id).count() == 1
    audit = db.query(AuditLog).filter(AuditLog.action == "ADMIN_CHECK_OUT_OVERRIDE").one()
    assert audit.actor_user_id == admin.id
