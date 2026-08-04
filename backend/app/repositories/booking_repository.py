from sqlalchemy.orm import Session


from app.models.booking import Booking
from app.config.settings import settings

from sqlalchemy.orm import joinedload
# =====================================================
# CREATE BOOKING
# =====================================================


def create_booking(

    db:Session,

    user_id:int,

    data,
    commit: bool = True

):


    booking = Booking(

        user_id=user_id,

        slot_id=data.slot_id,

        start_time=data.start_time,

        end_time=data.end_time,

        status="PENDING",
        hold_amount=settings.SIMULATED_HOLD_AMOUNT,
        payment_status="HELD",

    )



    db.add(booking)


    if commit:
        db.commit()
        db.refresh(booking)
    else:
        db.flush()


    return booking






# =====================================================
# GET USER BOOKINGS
# =====================================================


def get_user_bookings(

    db:Session,

    user_id:int

):


    return (

        db.query(Booking)

        .filter(

            Booking.user_id == user_id

        )

        .order_by(

            Booking.created_at.desc()

        )

        .all()

    )






# =====================================================
# GET BOOKING BY ID
# =====================================================


def get_booking_by_id(

    db:Session,

    booking_id:int

):


    return (

        db.query(Booking)

        .filter(

            Booking.id == booking_id

        )

        .first()

    )







# =====================================================
# CANCEL BOOKING
# =====================================================


def cancel_booking(

    db:Session,

    booking:Booking,
    commit: bool = True

):


    booking.status = "CANCELLED"
    booking.payment_status = "REFUNDED"

    if booking.qr_code:
        booking.qr_code.status = "CANCELLED"

    if commit:
        db.commit()
        db.refresh(booking)



    return booking
