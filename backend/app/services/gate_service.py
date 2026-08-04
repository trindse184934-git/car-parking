from datetime import datetime, timezone
from decimal import Decimal
from math import ceil
import re

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.audit_log import AuditLog
from app.models.fee_summary import FeeSummary
from app.models.gate_event import GateEvent
from app.models.parking_session import ParkingSession
from app.models.qr_code import QRCode
from app.models.vehicle import Vehicle


def normalize_plate(plate_number: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", plate_number.upper())


def _get_replayed_session(db: Session, event_id: str, event_type: str):
    event = db.query(GateEvent).filter(GateEvent.event_id == event_id).first()
    if not event:
        return None
    if event.event_type != event_type or not event.parking_session_id:
        raise HTTPException(status_code=409, detail="Gate event ID was already used")
    return db.get(ParkingSession, event.parking_session_id)


def _find_qr_for_update(db: Session, qr_token: str) -> QRCode:
    qr = (
        db.query(QRCode)
        .filter(QRCode.qr_token == qr_token)
        .with_for_update()
        .first()
    )
    if not qr:
        raise HTTPException(status_code=404, detail="QR not found")
    return qr


def get_checkout_preview(db: Session, qr_token: str) -> ParkingSession:
    qr = db.query(QRCode).filter(QRCode.qr_token == qr_token).first()
    if not qr:
        raise HTTPException(status_code=404, detail="QR not found")

    session = (
        db.query(ParkingSession)
        .filter(
            ParkingSession.booking_id == qr.booking_id,
            ParkingSession.status == "ACTIVE",
        )
        .first()
    )
    if not session:
        raise HTTPException(status_code=409, detail="No active parking session for this QR")
    if not session.entry_image_key:
        raise HTTPException(status_code=409, detail="Check-in image is unavailable")
    return session


def _add_audit_log(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    action: str,
    previous_status: str | None,
    next_status: str | None,
    reason: str | None = None,
    actor_user_id: int | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            previous_status=previous_status,
            next_status=next_status,
            reason=reason,
        )
    )


def _close_session(
    db: Session,
    session: ParkingSession,
    *,
    match_result: str,
    override_reason: str | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    entry_at = session.entry_at or now
    if entry_at.tzinfo is None:
        entry_at = entry_at.replace(tzinfo=timezone.utc)
    parked_hours = max(1, ceil((now - entry_at).total_seconds() / 3600))
    hold_amount = Decimal(session.booking.hold_amount or settings.SIMULATED_HOLD_AMOUNT)
    final_fee = Decimal(parked_hours * settings.SIMULATED_HOURLY_RATE)
    db.add(
        FeeSummary(
            parking_session_id=session.id,
            hold_amount=hold_amount,
            final_fee=final_fee,
            refund_amount=max(Decimal(0), hold_amount - final_fee),
            additional_amount=max(Decimal(0), final_fee - hold_amount),
        )
    )
    session.status = "CLOSED"
    session.match_result = match_result
    session.override_reason = override_reason
    session.exit_at = now
    session.booking.status = "CLOSED"
    session.booking.payment_status = "CAPTURED"
    session.booking.qr_code.status = "CLOSED"
    session.booking.slot.status = "AVAILABLE"


def check_in(
    db: Session,
    *,
    qr_token: str,
    plate_number: str,
    event_id: str,
    image_key: str | None = None,
    camera_id: str | None = None,
    confidence: float | None = None,
) -> ParkingSession:
    replayed = _get_replayed_session(db, event_id, "CHECK_IN")
    if replayed:
        return replayed

    normalized_plate = normalize_plate(plate_number)
    if not normalized_plate:
        raise HTTPException(status_code=422, detail="A valid plate number is required")

    try:
        qr = _find_qr_for_update(db, qr_token)
        booking = qr.booking
        if qr.status != "PENDING" or booking.status != "PENDING":
            raise HTTPException(status_code=409, detail="Booking is not pending check-in")
        if qr.expires_at and qr.expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=410, detail="QR has expired")
        if booking.slot.status not in {"RESERVED", "BOOKED"}:
            raise HTTPException(status_code=409, detail="Slot is not reserved for this booking")

        vehicle = db.query(Vehicle).filter(Vehicle.plate_number == normalized_plate).first()
        if vehicle and vehicle.user_id != booking.user_id:
            raise HTTPException(status_code=409, detail="Vehicle belongs to another user")
        if not vehicle:
            vehicle = Vehicle(
                user_id=booking.user_id,
                plate_number=normalized_plate,
                image_path=image_key,
            )
            db.add(vehicle)
            db.flush()
        booking.vehicle_id = vehicle.id

        session = ParkingSession(
            booking_id=booking.id,
            user_id=booking.user_id,
            slot_id=booking.slot_id,
            entry_plate_number=normalized_plate,
            entry_image_key=image_key,
            entry_confidence=confidence,
            status="ACTIVE",
            match_result="PENDING_EXIT",
        )
        db.add(session)
        db.flush()

        booking.status = "ACTIVE"
        qr.status = "ACTIVE"
        booking.slot.status = "OCCUPIED"
        db.add(
            GateEvent(
                event_id=event_id,
                event_type="CHECK_IN",
                booking_id=booking.id,
                parking_session_id=session.id,
                camera_id=camera_id,
                image_key=image_key,
                plate_number=normalized_plate,
                confidence=confidence,
                decision="APPROVED",
            )
        )
        _add_audit_log(
            db,
            entity_type="BOOKING",
            entity_id=booking.id,
            action="CHECK_IN",
            previous_status="PENDING",
            next_status="ACTIVE",
        )
        db.commit()
        db.refresh(session)
        return session
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def check_out(
    db: Session,
    *,
    qr_token: str,
    event_id: str,
    confirmed: bool,
    plate_number: str | None = None,
    image_key: str | None = None,
    camera_id: str | None = None,
) -> ParkingSession:
    replayed = _get_replayed_session(db, event_id, "CHECK_OUT")
    if replayed:
        return replayed

    try:
        qr = _find_qr_for_update(db, qr_token)
        booking = qr.booking
        session = booking.parking_session
        if qr.status != "ACTIVE" or booking.status != "ACTIVE" or not session:
            raise HTTPException(status_code=409, detail="No active parking session for this QR")
        if session.status != "ACTIVE":
            raise HTTPException(status_code=409, detail="Parking session needs admin review")

        if not confirmed:
            db.add(
                GateEvent(
                    event_id=event_id,
                    event_type="CHECK_OUT",
                    booking_id=booking.id,
                    parking_session_id=session.id,
                    status="DENIED",
                    camera_id=camera_id,
                    image_key=image_key,
                    plate_number=normalize_plate(plate_number) if plate_number else None,
                    decision="DENIED",
                    failure_reason="Admin did not confirm vehicle exit",
                )
            )
            _add_audit_log(
                db,
                entity_type="PARKING_SESSION",
                entity_id=session.id,
                action="CHECK_OUT_DENIED",
                previous_status="ACTIVE",
                next_status="ACTIVE",
                reason="Admin did not confirm vehicle exit",
            )
            db.commit()
            db.refresh(session)
            return session

        normalized_exit_plate = normalize_plate(plate_number or "")
        if not normalized_exit_plate or not image_key:
            raise HTTPException(status_code=422, detail="Exit plate number and image are required")

        session.exit_plate_number = normalized_exit_plate
        session.exit_image_key = image_key
        plates_match = normalized_exit_plate == normalize_plate(session.entry_plate_number)
        if plates_match:
            _close_session(db, session, match_result="MATCHED")
        else:
            session.status = "REVIEW_REQUIRED"
            session.match_result = "MISMATCH"

        db.add(
            GateEvent(
                event_id=event_id,
                event_type="CHECK_OUT",
                booking_id=booking.id,
                parking_session_id=session.id,
                status="PROCESSED" if plates_match else "REVIEW_REQUIRED",
                camera_id=camera_id,
                image_key=image_key,
                plate_number=normalized_exit_plate,
                decision="APPROVED" if plates_match else "REVIEW_REQUIRED",
                failure_reason=None if plates_match else "Exit plate does not match the check-in plate",
            )
        )
        _add_audit_log(
            db,
            entity_type="PARKING_SESSION",
            entity_id=session.id,
            action="CHECK_OUT",
            previous_status="ACTIVE",
            next_status="CLOSED" if plates_match else "REVIEW_REQUIRED",
            reason=(
                "Admin captured the exit image and confirmed the matching plate"
                if plates_match
                else "Exit plate does not match the check-in plate"
            ),
        )
        db.commit()
        db.refresh(session)
        return session
    except HTTPException:
        if db.is_active:
            db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def override_checkout(
    db: Session,
    *,
    session_id: int,
    admin_user_id: int,
    reason: str,
    corrected_plate_number: str | None = None,
) -> ParkingSession:
    session = (
        db.query(ParkingSession)
        .filter(ParkingSession.id == session_id)
        .with_for_update()
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Parking session not found")
    if session.status != "REVIEW_REQUIRED":
        raise HTTPException(status_code=409, detail="Parking session does not need review")

    try:
        if corrected_plate_number:
            normalized_plate = normalize_plate(corrected_plate_number)
            if not normalized_plate:
                raise HTTPException(status_code=422, detail="A valid corrected plate number is required")
            session.exit_plate_number = normalized_plate
        _close_session(
            db,
            session,
            match_result="OVERRIDDEN",
            override_reason=reason,
        )
        _add_audit_log(
            db,
            actor_user_id=admin_user_id,
            entity_type="PARKING_SESSION",
            entity_id=session.id,
            action="ADMIN_CHECK_OUT_OVERRIDE",
            previous_status="REVIEW_REQUIRED",
            next_status="CLOSED",
            reason=reason,
        )
        db.commit()
        db.refresh(session)
        return session
    except Exception:
        db.rollback()
        raise
