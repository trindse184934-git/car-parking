from sqlalchemy.orm import Session

from app.repositories.parking_repository import (
    create_parking_lot,
    create_slots
)



def create_new_parking_lot(
    db: Session,
    data
):


    try:
        lot = create_parking_lot(
            db,
            data,
            commit=False
        )

        create_slots(
            db,
            lot.id,
            data.total_slots,
            commit=False
        )

        db.commit()
    except Exception:
        db.rollback()
        raise


    db.refresh(lot)

    return lot
