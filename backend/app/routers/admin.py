from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session


from app.database.session import get_db


from app.dependencies.permission import require_admin


from app.schemas.parking import (
    ParkingLotCreate,
    ParkingLotUpdate,
    ParkingLotResponse,
    ParkingSlotResponse
)
from app.schemas.admin import SessionOverrideRequest
from app.schemas.admin_dashboard import (
    AuditLogResponse,
    AwsIntegrationStatusResponse,
    AwsIntegrationCheckResponse,
    AwsStorageSettingsUpdate,
    AwsServiceSettingsUpdate,
    DashboardResponse,
    GateEventResponse,
    ParkingSessionResponse,
    RevenueResponse,
    SlotObservationCreate,
    SlotObservationResponse,
)
from app.schemas.parking import ParkingSlotCreate, ParkingSlotUpdate


from app.repositories.parking_repository import (
    get_all_lots,
    get_slots_by_lot
)
from app.services.parking_service import create_new_parking_lot
from app.services.booking_service import expire_no_show_bookings
from app.services.gate_service import override_checkout
from app.services.admin_service import (
    get_aws_integration_status,
    check_aws_integration,
    get_dashboard,
    list_sessions,
    record_slot_observation,
    get_revenue,
    list_audit_logs,
    list_gate_events,
    reject_session_review,
)
from app.models.parking_slot import ParkingSlot
from app.models.parking_lot import ParkingLot
from app.models.booking import Booking
from app.models.slot_observation import SlotObservation
from app.services.ai_service import recognize_slot_occupancy
from app.services.system_setting_service import load_aws_storage_settings, save_aws_service_settings, save_aws_storage_settings



router = APIRouter(
    prefix="/admin",
    tags=["Admin"]
)



# =========================
# ADMIN DASHBOARD
# =========================

@router.get("/dashboard", response_model=DashboardResponse)
def admin_dashboard(
    db: Session = Depends(get_db),
    user = Depends(require_admin)
):
    return get_dashboard(db)


@router.get("/integrations/aws", response_model=AwsIntegrationStatusResponse)
def aws_integration_status(
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    return get_aws_integration_status(db)


@router.put("/integrations/aws/storage", response_model=AwsIntegrationStatusResponse)
def update_aws_storage_settings(
    data: AwsStorageSettingsUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    save_aws_storage_settings(
        db,
        storage_provider=data.storage_provider,
        aws_region=data.aws_region,
        s3_bucket=data.s3_bucket,
        admin_user_id=user.id,
    )
    return get_aws_integration_status(db)


@router.put("/integrations/aws/services", response_model=AwsIntegrationStatusResponse)
def update_aws_service_settings(
    data: AwsServiceSettingsUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    save_aws_service_settings(db, values=data.model_dump(), admin_user_id=user.id)
    return get_aws_integration_status(db)


@router.get("/integrations/aws/check", response_model=AwsIntegrationCheckResponse)
def aws_integration_check(service: str, db: Session = Depends(get_db), user=Depends(require_admin)):
    return check_aws_integration(service, db)



# =========================
# CREATE PARKING LOT
# =========================

@router.post(
    "/parking-lots",
    response_model=ParkingLotResponse
)
def create_lot(
    data: ParkingLotCreate,
    db: Session = Depends(get_db),
    user = Depends(require_admin)
):

    return create_new_parking_lot(db, data)



# =========================
# GET ALL PARKING LOTS
# =========================

@router.get(
    "/parking-lots",
    response_model=list[ParkingLotResponse]
)
def list_lots(
    db: Session = Depends(get_db),
    user = Depends(require_admin)
):

    return get_all_lots(db)


@router.patch("/parking-lots/{lot_id}", response_model=ParkingLotResponse)
def update_lot(
    lot_id: int,
    data: ParkingLotUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    from fastapi import HTTPException

    lot = db.get(ParkingLot, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Parking lot not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(lot, field, value)
    db.commit()
    db.refresh(lot)
    return lot


@router.delete("/parking-lots/{lot_id}")
def delete_lot(
    lot_id: int,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    from fastapi import HTTPException

    lot = db.get(ParkingLot, lot_id)
    if not lot:
        raise HTTPException(status_code=404, detail="Parking lot not found")
    slot_ids = [slot.id for slot in lot.slots]
    if slot_ids and db.query(Booking).filter(Booking.slot_id.in_(slot_ids)).first():
        raise HTTPException(status_code=409, detail="Parking lot has booking history; mark it inactive instead")
    db.delete(lot)
    db.commit()
    return {"deleted": True, "lot_id": lot_id}



# =========================
# GET PARKING SLOTS
# =========================

@router.get(
    "/parking-lots/{lot_id}/slots",
    response_model=list[ParkingSlotResponse]
)
def list_slots(
    lot_id:int,
    db: Session = Depends(get_db),
    user = Depends(require_admin)
):

    return get_slots_by_lot(
        db,
        lot_id
    )


@router.post("/sessions/{session_id}/override")
def override_session_checkout(
    session_id: int,
    data: SessionOverrideRequest,
    db: Session = Depends(get_db),
    user = Depends(require_admin),
):
    session = override_checkout(
        db,
        session_id=session_id,
        admin_user_id=user.id,
        reason=data.reason,
        corrected_plate_number=data.corrected_plate_number,
    )
    return {
        "session_id": session.id,
        "status": session.status,
        "match_result": session.match_result,
    }


@router.post("/sessions/{session_id}/reject")
def reject_session_checkout(
    session_id: int,
    data: SessionOverrideRequest,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    session = reject_session_review(
        db,
        session_id=session_id,
        admin_user_id=user.id,
        reason=data.reason,
    )
    return {
        "session_id": session.id,
        "status": session.status,
        "decision": "DENIED",
    }


@router.post("/jobs/expire-no-shows")
def expire_no_shows(
    db: Session = Depends(get_db),
    user = Depends(require_admin),
):
    return {"expired_bookings": expire_no_show_bookings(db)}


@router.get("/sessions", response_model=list[ParkingSessionResponse])
def admin_sessions(
    status: str | None = None,
    db: Session = Depends(get_db),
    user = Depends(require_admin),
):
    return list_sessions(db, status=status)


@router.get("/gate-events", response_model=list[GateEventResponse])
def admin_gate_events(limit: int = 100, db: Session = Depends(get_db), user=Depends(require_admin)):
    return list_gate_events(db, limit=min(max(limit, 1), 500))


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def admin_audit_logs(limit: int = 100, db: Session = Depends(get_db), user=Depends(require_admin)):
    return list_audit_logs(db, limit=min(max(limit, 1), 500))


@router.get("/revenue", response_model=RevenueResponse)
def admin_revenue(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    return get_revenue(db, date_from=date_from, date_to=date_to)


@router.get("/slots", response_model=list[ParkingSlotResponse])
def admin_slots(
    db: Session = Depends(get_db),
    user = Depends(require_admin),
):
    return db.query(ParkingSlot).order_by(ParkingSlot.lot_id, ParkingSlot.slot_number).all()


@router.post("/slot-observations", response_model=SlotObservationResponse)
def create_slot_observation(
    data: SlotObservationCreate,
    db: Session = Depends(get_db),
    user = Depends(require_admin),
):
    load_aws_storage_settings(db)
    occupied, confidence = data.occupied, data.confidence
    if occupied is None:
        occupied, confidence = recognize_slot_occupancy(data.image_key)
    observation, expected_occupied, violation_detected = record_slot_observation(
        db,
        slot_id=data.slot_id,
        occupied=occupied,
        confidence=confidence,
        image_key=data.image_key,
    )
    return SlotObservationResponse(
        id=observation.id,
        slot_id=observation.slot_id,
        occupied=observation.occupied,
        confidence=observation.confidence,
        expected_occupied=expected_occupied,
        violation_detected=violation_detected,
        image_key=observation.image_key,
        observed_at=observation.observed_at,
    )


@router.get("/slot-observations", response_model=list[SlotObservationResponse])
def list_slot_observations(
    slot_id: int | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    user=Depends(require_admin),
):
    query = db.query(SlotObservation).order_by(SlotObservation.observed_at.desc())
    if slot_id is not None:
        query = query.filter(SlotObservation.slot_id == slot_id)
    observations = query.limit(min(max(limit, 1), 500)).all()
    return [
        SlotObservationResponse(
            id=item.id,
            slot_id=item.slot_id,
            occupied=item.occupied,
            confidence=item.confidence,
            expected_occupied=db.get(ParkingSlot, item.slot_id).status == "OCCUPIED",
            violation_detected=(db.get(ParkingSlot, item.slot_id).status == "OCCUPIED") != item.occupied,
            image_key=item.image_key,
            observed_at=item.observed_at,
        )
        for item in observations
    ]
@router.post("/parking-lots/{lot_id}/slots", response_model=ParkingSlotResponse)
def create_slot(lot_id: int, data: ParkingSlotCreate, db: Session = Depends(get_db), user=Depends(require_admin)):
    lot = db.get(ParkingLot, lot_id)
    if not lot:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Parking lot not found")
    slot = ParkingSlot(lot_id=lot_id, slot_number=data.slot_number, slot_type=data.slot_type, monitored=data.monitored)
    db.add(slot)
    lot.total_slots = (lot.total_slots or 0) + 1
    db.commit()
    db.refresh(slot)
    return slot


@router.patch("/slots/{slot_id}", response_model=ParkingSlotResponse)
def update_slot(slot_id: int, data: ParkingSlotUpdate, db: Session = Depends(get_db), user=Depends(require_admin)):
    from fastapi import HTTPException
    slot = db.get(ParkingSlot, slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found")
    if data.status is not None:
        if data.status == "OUT_OF_SERVICE" and slot.status in {"RESERVED", "OCCUPIED"}:
            raise HTTPException(status_code=409, detail="An active slot cannot be disabled")
        slot.status = data.status
    if data.slot_type is not None:
        slot.slot_type = data.slot_type
    if data.monitored is not None:
        slot.monitored = data.monitored
    db.commit()
    db.refresh(slot)
    return slot


@router.delete("/slots/{slot_id}")
def delete_slot(slot_id: int, db: Session = Depends(get_db), user=Depends(require_admin)):
    from fastapi import HTTPException

    slot = db.get(ParkingSlot, slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found")
    if db.query(Booking).filter(Booking.slot_id == slot.id).first():
        raise HTTPException(status_code=409, detail="Parking slot has booking history; mark it out of service instead")
    lot = db.get(ParkingLot, slot.lot_id)
    db.delete(slot)
    if lot:
        lot.total_slots = max((lot.total_slots or 1) - 1, 0)
    db.commit()
    return {"deleted": True, "slot_id": slot_id}
