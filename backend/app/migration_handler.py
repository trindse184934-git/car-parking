from alembic import command
from alembic.config import Config


DEMO_SLOT_NUMBERS = tuple(
    f"{zone}{number}"
    for zone in ("A", "B", "C")
    for number in range(1, 9)
)


def _seed_operational_map() -> None:
    """Create the non-sensitive demo lot used by both local and AWS deployments."""
    from app.database.database import SessionLocal
    from app.models.parking_lot import ParkingLot
    from app.models.parking_slot import ParkingSlot

    db = SessionLocal()
    try:
        lot = db.query(ParkingLot).filter(ParkingLot.name == "Workshop Demo Lot").first()
        if not lot:
            lot = ParkingLot(
                name="Workshop Demo Lot",
                location="Main Gate",
                total_slots=len(DEMO_SLOT_NUMBERS),
                status="ACTIVE",
            )
            db.add(lot)
            db.flush()
        else:
            lot.total_slots = len(DEMO_SLOT_NUMBERS)

        existing = {
            slot.slot_number: slot
            for slot in db.query(ParkingSlot).filter(ParkingSlot.lot_id == lot.id)
        }
        for slot_number in DEMO_SLOT_NUMBERS:
            slot = existing.get(slot_number)
            if not slot:
                db.add(
                    ParkingSlot(
                        lot_id=lot.id,
                        slot_number=slot_number,
                        status="AVAILABLE",
                        monitored=slot_number in {"A1", "A2"},
                    )
                )
            elif slot_number in {"A1", "A2"}:
                slot.monitored = True
        db.commit()
    finally:
        db.close()


def handler(event, context):
    if event.get("RequestType") == "Delete":
        return {"PhysicalResourceId": "smart-parking-schema"}

    config = Config("/var/task/alembic.ini")
    command.upgrade(config, "head")
    _seed_operational_map()
    return {"PhysicalResourceId": "smart-parking-schema"}
