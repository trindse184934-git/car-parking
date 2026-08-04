from app.models.parking_lot import ParkingLot
from app.models.parking_slot import ParkingSlot
from app.models.user import User
from scripts.seed_workshop import seed_workshop


def test_workshop_seed_is_idempotent(db):
    first = seed_workshop(db, "AdminPassword123!", "UserPassword123!")
    second = seed_workshop(db, "AdminPassword123!", "UserPassword123!")

    assert first == {"created_users": 2, "created_slots": 24}
    assert second == {"created_users": 0, "created_slots": 0}
    assert db.query(User).filter(User.role == "ADMIN").count() == 1
    lot = db.query(ParkingLot).filter(ParkingLot.name == "Workshop Demo Lot").one()
    assert lot.total_slots == 24
    assert db.query(ParkingSlot).filter(ParkingSlot.lot_id == lot.id).count() == 24
