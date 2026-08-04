from datetime import datetime

from fastapi import APIRouter, Depends, Query

from sqlalchemy.orm import Session

from app.database.session import get_db
from app.dependencies.permission import require_admin

from app.schemas.parking import (
    ParkingLotCreate,
    ParkingLotResponse,
    ParkingSlotResponse
)

from app.services.parking_service import (
    create_new_parking_lot
)

from app.repositories.parking_repository import (
    get_all_lots,
    get_slots_by_lot
)
from app.models.booking import Booking



router = APIRouter(
    prefix="/parking",
    tags=["Parking"]
)



@router.post(
    "/lots",
    response_model=ParkingLotResponse
)
def create_lot(
    data: ParkingLotCreate,
    db: Session = Depends(get_db),
    user = Depends(require_admin)
):

    return create_new_parking_lot(
        db,
        data
    )



@router.get(
    "/lots",
    response_model=list[ParkingLotResponse]
)
def list_lots(
    db: Session = Depends(get_db)
):

    return get_all_lots(db)



@router.get(
    "/lots/{lot_id}/slots",
    response_model=list[ParkingSlotResponse]
)
def list_slots(
    lot_id: int,
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    db: Session = Depends(get_db)
):
    slots = get_slots_by_lot(db, lot_id)
    if not start_time or not end_time:
        return slots
    overlaps = {
        row[0]
        for row in db.query(Booking.slot_id).filter(
            Booking.slot_id.in_([slot.id for slot in slots]),
            Booking.status.in_(("PENDING", "ACTIVE", "BOOKED")),
            Booking.start_time < end_time,
            Booking.end_time > start_time,
        )
    }
    return [
        {
            "id": slot.id,
            "lot_id": slot.lot_id,
            "slot_number": slot.slot_number,
            "status": slot.status,
            "slot_type": slot.slot_type,
            "monitored": slot.monitored,
            "available_for_period": slot.id not in overlaps and slot.status != "OUT_OF_SERVICE",
        }
        for slot in slots
    ]
