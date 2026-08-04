from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.dependencies.auth import get_current_user

from app.schemas.vehicle import (
    VehicleCreate,
    VehicleResponse
)

from app.repositories.vehicle_repository import (
    create_vehicle,
    get_user_vehicles,
    get_vehicle_by_plate
)

router = APIRouter(
    prefix="/vehicles",
    tags=["Vehicles"]
)


@router.post(
    "",
    response_model=VehicleResponse
)
def register_vehicle(
    data: VehicleCreate,
    db: Session = Depends(get_db),
    user = Depends(get_current_user)
):

    existing = get_vehicle_by_plate(
        db,
        data.plate_number
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Plate already exists"
        )

    return create_vehicle(
        db,
        user.id,
        data
    )


@router.get(
    "",
    response_model=list[VehicleResponse]
)
def my_vehicles(
    db: Session = Depends(get_db),
    user = Depends(get_current_user)
):

    return get_user_vehicles(
        db,
        user.id
    )