import os

from app.database.database import SessionLocal
from app.models.parking_lot import ParkingLot
from app.models.parking_slot import ParkingSlot
from app.models.user import User
from app.services.auth_service import hash_password


DEMO_SLOT_NUMBERS = tuple(
    f"{zone}{number}"
    for zone in ("A", "B", "C")
    for number in range(1, 9)
)


def seed_workshop(db, admin_password: str, user_password: str) -> dict[str, int]:
    created_users = 0
    for email, role, password in (
        ("admin@workshop.local", "ADMIN", admin_password),
        ("driver@workshop.local", "USER", user_password),
    ):
        user = db.query(User).filter(User.email == email).first()
        if not user:
            db.add(
                User(
                    email=email,
                    password=hash_password(password),
                    role=role,
                    status="ACTIVE",
                )
            )
            created_users += 1
        elif user.role != role:
            user.role = role

    lot = db.query(ParkingLot).filter(ParkingLot.name == "Workshop Demo Lot").first()
    created_slots = 0
    if not lot:
        lot = ParkingLot(
            name="Workshop Demo Lot",
            location="Main Gate",
            total_slots=len(DEMO_SLOT_NUMBERS),
            status="ACTIVE",
        )
        db.add(lot)
        db.flush()
    elif lot.total_slots != len(DEMO_SLOT_NUMBERS):
        lot.total_slots = len(DEMO_SLOT_NUMBERS)

    existing_slots = {
        slot.slot_number: slot
        for slot in db.query(ParkingSlot).filter(ParkingSlot.lot_id == lot.id)
    }
    for slot_number in DEMO_SLOT_NUMBERS:
        if slot_number not in existing_slots:
            db.add(
                ParkingSlot(
                    lot_id=lot.id,
                    slot_number=slot_number,
                    status="AVAILABLE",
                    monitored=slot_number in {"A1", "A2"},
                )
            )
            created_slots += 1
        elif slot_number in {"A1", "A2"}:
            existing_slots[slot_number].monitored = True

    db.commit()
    return {"created_users": created_users, "created_slots": created_slots}


def main() -> None:
    admin_password = os.environ.get("SEED_ADMIN_PASSWORD")
    user_password = os.environ.get("SEED_USER_PASSWORD")
    if not admin_password or not user_password:
        raise SystemExit("Set SEED_ADMIN_PASSWORD and SEED_USER_PASSWORD before seeding")

    db = SessionLocal()
    try:
        result = seed_workshop(db, admin_password, user_password)
        print(f"Workshop seed complete: {result}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
