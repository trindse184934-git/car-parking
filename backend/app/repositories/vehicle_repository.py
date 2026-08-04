from sqlalchemy.orm import Session

from app.models.vehicle import Vehicle

from app.models.vehicle import Vehicle



# ==========================
# Manual vehicle create
# ==========================

def create_vehicle(
    db: Session,
    user_id: int,
    data
):

    vehicle = Vehicle(

        user_id=user_id,

        plate_number=data.plate_number,

        vehicle_type=data.vehicle_type

    )


    db.add(vehicle)

    db.commit()

    db.refresh(vehicle)

    return vehicle





# ==========================
# AI vehicle create
# ==========================



def create_vehicle_from_ai(
    db,
    user_id,
    plate_number=None,
    vehicle_type=None,
    color=None,
    brand=None,
    image_path=None
):


    vehicle = Vehicle(

        user_id=user_id,

        plate_number=plate_number,

        vehicle_type=vehicle_type,

        color=color,

        brand=brand,

        image_path=image_path

    )


    db.add(vehicle)

    db.commit()

    db.refresh(vehicle)


    return vehicle





def get_user_vehicles(
    db: Session,
    user_id: int
):

    return (

        db.query(Vehicle)

        .filter(
            Vehicle.user_id == user_id
        )

        .all()

    )





def get_vehicle_by_plate(
    db: Session,
    plate_number: str
):

    return (

        db.query(Vehicle)

        .filter(
            Vehicle.plate_number == plate_number
        )

        .first()

    )





def get_vehicle_by_id(
    db: Session,
    vehicle_id: int
):

    return (

        db.query(Vehicle)

        .filter(
            Vehicle.id == vehicle_id
        )

        .first()

    )