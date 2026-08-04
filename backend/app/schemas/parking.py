from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime


class ParkingLotCreate(BaseModel):

    name: str
    location: str
    total_slots: int


class ParkingLotUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    location: str | None = Field(default=None, min_length=1, max_length=255)
    status: str | None = Field(default=None, pattern="^(ACTIVE|INACTIVE)$")



class ParkingLotResponse(BaseModel):

    id: int
    name: str
    location: str
    total_slots: int
    status: str
    created_at: datetime


    model_config = ConfigDict(from_attributes=True)



class ParkingSlotResponse(BaseModel):

    id: int
    lot_id: int
    slot_number: str
    status: str
    slot_type: str
    monitored: bool = False
    available_for_period: bool | None = None


    model_config = ConfigDict(from_attributes=True)


class ParkingSlotCreate(BaseModel):
    slot_number: str = Field(min_length=1, max_length=20)
    slot_type: str = "CAR"
    monitored: bool = False


class ParkingSlotUpdate(BaseModel):
    status: str | None = None
    slot_type: str | None = None
    monitored: bool | None = None
