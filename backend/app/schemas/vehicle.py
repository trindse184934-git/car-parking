from pydantic import BaseModel, ConfigDict


class VehicleCreate(BaseModel):

    plate_number: str

    vehicle_type: str


class VehicleResponse(BaseModel):

    id: int

    user_id: int

    plate_number: str

    vehicle_type: str

    model_config = ConfigDict(from_attributes=True)
