from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.dependencies.permission import require_admin
from app.schemas.gate import GateCheckInRequest, GateCheckOutRequest, GateCheckoutPreviewResponse, GateResponse
from app.services.gate_service import check_in, check_out, get_checkout_preview


router = APIRouter(prefix="/gate", tags=["Gate"])


@router.get("/check-out-preview", response_model=GateCheckoutPreviewResponse)
def gate_check_out_preview(qr_token: str, db: Session = Depends(get_db), user=Depends(require_admin)):
    session = get_checkout_preview(db, qr_token)
    return GateCheckoutPreviewResponse(
        session_id=session.id,
        booking_id=session.booking_id,
        slot_id=session.slot_id,
        status=session.status,
        entry_plate_number=session.entry_plate_number,
        entry_image_key=session.entry_image_key,
        entry_at=session.entry_at.isoformat(),
    )


@router.post("/check-in", response_model=GateResponse)
def gate_check_in(data: GateCheckInRequest, db: Session = Depends(get_db), user=Depends(require_admin)):
    session = check_in(
        db,
        qr_token=data.qr_token,
        plate_number=data.plate_number,
        event_id=data.event_id,
        image_key=data.image_key,
        camera_id=data.camera_id,
        confidence=None,
    )
    return GateResponse(
        session_id=session.id,
        booking_id=session.booking_id,
        slot_id=session.slot_id,
        status=session.status,
        plate_number=session.entry_plate_number,
        match_result=session.match_result,
        decision="APPROVED",
        confidence=float(session.entry_confidence) if session.entry_confidence is not None else None,
        image_key=session.entry_image_key,
    )


@router.post("/check-out", response_model=GateResponse)
def gate_check_out(data: GateCheckOutRequest, db: Session = Depends(get_db), user=Depends(require_admin)):
    session = check_out(
        db,
        qr_token=data.qr_token,
        event_id=data.event_id,
        confirmed=data.confirmed,
        plate_number=data.plate_number,
        image_key=data.image_key,
        camera_id=data.camera_id,
    )
    return GateResponse(
        session_id=session.id,
        booking_id=session.booking_id,
        slot_id=session.slot_id,
        status=session.status,
        plate_number=session.exit_plate_number or session.entry_plate_number,
        match_result=session.match_result,
        decision="APPROVED" if session.status == "CLOSED" else ("REVIEW_REQUIRED" if session.status == "REVIEW_REQUIRED" else "DENIED"),
        confidence=float(session.exit_confidence) if session.exit_confidence is not None else None,
        image_key=session.exit_image_key or session.entry_image_key,
    )
