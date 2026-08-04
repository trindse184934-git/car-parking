from fastapi import HTTPException
from sqlalchemy.orm import Session

from datetime import datetime, timezone

from app.models.qr_code import QRCode

from app.repositories.vehicle_repository import (
    create_vehicle_from_ai
)



def verify_qr(
    db: Session,
    token: str
):

    qr = (
        db.query(QRCode)
        .filter(
            QRCode.qr_token == token,
            QRCode.status.in_(("PENDING", "ACTIVE"))
        )
        .first()
    )


    if not qr:

        raise HTTPException(
            status_code=404,
            detail="QR not found"
        )


    return qr





def check_booking_time(
    booking
):

    now = datetime.now(
        timezone.utc
    )


    if booking.status not in {"PENDING", "BOOKED"}:

        raise HTTPException(
            status_code=400,
            detail="Booking not valid"
        )



    if now < booking.start_time:

        raise HTTPException(
            status_code=400,
            detail="Too early"
        )



    if now > booking.end_time:

        raise HTTPException(
            status_code=400,
            detail="Booking expired"
        )


    return True





def save_vehicle_after_checkin(
    db: Session,
    booking,
    vehicle_result
):


    """
    vehicle_result example:

    {
        "image_path":
        "uploads/vehicles/car.jpg",

        "detections":
        [
            {
                "class":"car",
                "confidence":0.9,
                "bbox":[1,2,3,4]
            }
        ],

        "plates":
        [
            {
                "plate":"51A12345",
                "confidence":0.95
            }
        ]
    }

    """



    detections = vehicle_result.get(
        "detections",
        []
    )


    # Không có xe detected
    if len(detections) == 0:

        raise HTTPException(
            status_code=400,
            detail="No vehicle detected during check-in"
        )



    # Lấy xe có confidence cao nhất

    detection = max(
        detections,
        key=lambda x:x["confidence"]
    )



    # Lấy kết quả biển số từ AI

    plates = vehicle_result.get(
        "plates",
        []
    )


    plate_number = None


    if len(plates) > 0:

        plate = max(
            plates,
            key=lambda x:x["confidence"]
        )

        plate_number = plate["plate"]


    else:

        plate_number = (
            f"TEMP_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        )



    if len(plates) > 0:

        plate_number = plates[0]["plate"]



    vehicle = create_vehicle_from_ai(

        db,

        user_id=booking.user_id,

        plate_number=plate_number,

        vehicle_type=detection["class"],

        image_path=vehicle_result["image_path"]

    )



    booking.vehicle_id = vehicle.id



    db.commit()


    db.refresh(
        vehicle
    )


    return vehicle






def check_in(
    db: Session,
    booking
):


    booking.status = "ACTIVE"



    if booking.qr_code:

        booking.qr_code.status = "ACTIVE"

    booking.slot.status = "OCCUPIED"



    db.commit()



    db.refresh(
        booking
    )



    return booking
