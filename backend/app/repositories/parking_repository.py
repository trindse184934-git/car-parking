from sqlalchemy.orm import Session

from app.models.parking_lot import ParkingLot
from app.models.parking_slot import ParkingSlot



def create_parking_lot(
    db: Session,
    data,
    commit: bool = True
):

    lot = ParkingLot(
        name=data.name,
        location=data.location,
        total_slots=data.total_slots
    )


    db.add(lot)

    if commit:
        db.commit()
        db.refresh(lot)
    else:
        db.flush()

    return lot



def get_all_lots(
    db: Session
):

    return db.query(
        ParkingLot
    ).all()



def get_slots_by_lot(
    db: Session,
    lot_id:int
):

    return db.query(
        ParkingSlot
    ).filter(
        ParkingSlot.lot_id == lot_id
    ).all()



def create_slots(
    db:Session,
    lot_id:int,
    total:int,
    commit: bool = True
):

    slots=[]


    for i in range(1,total+1):

        slot = ParkingSlot(
            lot_id=lot_id,
            slot_number=f"A{i}",
            status="AVAILABLE",
            slot_type="CAR"
        )

        slots.append(slot)


    db.add_all(slots)

    if commit:
        db.commit()
    else:
        db.flush()


    return slots
