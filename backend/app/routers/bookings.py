from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from sqlalchemy.orm import Session


from app.database.session import get_db


from app.dependencies.auth import get_current_user


from app.schemas.booking import (
    BookingCreate,
    BookingResponse
)


from app.repositories.booking_repository import (
    create_booking,
    get_user_bookings,
    get_booking_by_id,
    cancel_booking
)


from app.services.booking_service import (
    check_slot_available,
    ensure_user_can_create_booking,
    update_slot_status
)
from datetime import datetime, timezone
from decimal import Decimal

from app.services.qr_service import (
    generate_qr_token,
    create_qr_image
)


from app.repositories.qr_repository import (
    create_qr
)
from app.services.system_setting_service import load_aws_storage_settings


router = APIRouter(
    prefix="/bookings",
    tags=["Bookings"]
)



# =====================================================
# CREATE BOOKING
# =====================================================

@router.post(
    "",
    response_model=BookingResponse
)
def book_slot(
    data: BookingCreate,
    db: Session = Depends(get_db),
    user = Depends(get_current_user)
):


    ensure_user_can_create_booking(db, user)

    # Check slot availability

    check_slot_available(
        db,
        data.slot_id,
        data.start_time,
        data.end_time
    )


    try:
        booking = create_booking(
            db,
            user.id,
            data,
            commit=False
        )

        update_slot_status(
            db,
            data.slot_id,
            "RESERVED",
            commit=False
        )

        load_aws_storage_settings(db)
        token = generate_qr_token()
        qr_image = create_qr_image(token)
        qr = create_qr(
            db,
            booking.id,
            token,
            qr_image,
            expires_at=data.end_time,
            commit=False
        )

        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(booking)


    booking.qr_code = qr


    return {
        "id": booking.id,
        "user_id": booking.user_id,
        "slot_id": booking.slot_id,
        "start_time": booking.start_time,
        "end_time": booking.end_time,
        "status": booking.status,
        "hold_amount": booking.hold_amount,
        "refund_amount": booking.refund_amount,
        "payment_status": booking.payment_status,
        "qr_code": qr
    }





# =====================================================
# GET USER BOOKINGS
# =====================================================


@router.get(
    "",
    response_model=list[BookingResponse]
)
def my_bookings(

    db: Session = Depends(get_db),

    user = Depends(get_current_user)

):


    return get_user_bookings(

        db,

        user.id

    )





# =====================================================
# GET BOOKING DETAIL
# =====================================================


@router.get(
    "/{booking_id}",
    response_model=BookingResponse
)
def booking_detail(

    booking_id:int,

    db:Session = Depends(get_db),

    user = Depends(get_current_user)

):


    booking = get_booking_by_id(
        db,
        booking_id
    )


    if not booking:


        raise HTTPException(

            status_code=404,

            detail="Booking not found"

        )



    if booking.user_id != user.id:


        raise HTTPException(

            status_code=403,

            detail="Not your booking"

        )


    return booking





# =====================================================
# CANCEL BOOKING
# =====================================================


@router.delete(
    "/{booking_id}"
)
def cancel_my_booking(

    booking_id:int,

    db:Session = Depends(get_db),

    user = Depends(get_current_user)

):


    booking = get_booking_by_id(

        db,

        booking_id

    )



    if not booking:


        raise HTTPException(

            status_code=404,

            detail="Booking not found"

        )



    # Only owner can cancel

    if booking.user_id != user.id:


        raise HTTPException(

            status_code=403,

            detail="Not your booking"

        )




    # Already cancelled

    if booking.status == "CANCELLED":


        raise HTTPException(

            status_code=400,

            detail="Booking already cancelled"

        )

    if booking.status != "PENDING":
        raise HTTPException(
            status_code=409,
            detail="Only pending bookings can be cancelled"
        )




    try:
        now = datetime.now(timezone.utc)
        start_time = booking.start_time
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        refund_ratio = Decimal("1") if (start_time - now).total_seconds() >= 3600 else Decimal("0.2")
        booking.refund_amount = Decimal(booking.hold_amount) * refund_ratio
        booking.cancellation_reason = "USER_CANCELLED"
        cancel_booking(
            db,
            booking,
            commit=False
        )

        update_slot_status(
            db,
            booking.slot_id,
            "AVAILABLE",
            commit=False
        )

        db.commit()
    except Exception:
        db.rollback()
        raise



    return {

        "message":"Booking cancelled"

    }
