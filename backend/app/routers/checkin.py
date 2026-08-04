from functools import lru_cache

from fastapi import APIRouter, Depends

from sqlalchemy.orm import Session

from app.database.session import get_db


from app.schemas.checkin import (
    QRCheckInRequest,
    CheckInResponse
)


from app.services.checkin_service import (

    verify_qr,

    check_booking_time,

    check_in,

    save_vehicle_after_checkin
)


router = APIRouter(

    prefix="/checkin",

    tags=["Check-In"]

)



@lru_cache
def get_vehicle_ai():
    from app.ai.vehicle_ai_service import VehicleAIService

    return VehicleAIService()





@router.post(
    "",
    response_model=CheckInResponse
)
def qr_checkin(

    data:QRCheckInRequest,

    db:Session=Depends(get_db)

):


    # 1. QR verify

    qr = verify_qr(

        db,

        data.qr_token

    )


    booking = qr.booking



    # 2. Booking validation

    check_booking_time(
        booking
    )



    # 3. AI capture vehicle

    vehicle_result = (
        get_vehicle_ai().capture_vehicle(
            camera_id=0
        )
    )



    # 4. Save vehicle

    vehicle = (
        save_vehicle_after_checkin(
            db,
            booking,
            vehicle_result
        )
    )



    # 5. Complete checkin

    check_in(
        db,
        booking
    )



    return {


        "message":
        "Check-in successful",


        "booking_id":
        booking.id,


        "slot_id":
        booking.slot_id,


        "vehicle_id":
        vehicle.id


    }
