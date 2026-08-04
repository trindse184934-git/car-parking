from pydantic import BaseModel, ConfigDict, model_validator
from datetime import datetime
from decimal import Decimal


class FeeSummaryResponse(BaseModel):
    hold_amount: Decimal
    final_fee: Decimal
    refund_amount: Decimal
    additional_amount: Decimal
    currency: str
    status: str

    model_config = ConfigDict(from_attributes=True)


class SlotObservationSummary(BaseModel):
    occupied: bool
    confidence: Decimal | None = None
    image_key: str | None = None
    observed_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class BookingSlotSummary(BaseModel):
    id: int
    lot_id: int
    slot_number: str

    model_config = ConfigDict(from_attributes=True)


class ParkingSessionSummary(BaseModel):
    id: int
    entry_plate_number: str
    exit_plate_number: str | None = None
    status: str
    match_result: str | None = None
    entry_at: datetime
    exit_at: datetime | None = None
    entry_image_key: str | None = None
    entry_confidence: Decimal | None = None
    fee_summary: FeeSummaryResponse | None = None
    latest_slot_observation: SlotObservationSummary | None = None

    model_config = ConfigDict(from_attributes=True)


class QRCodeResponse(BaseModel):

    id:int

    qr_token:str

    qr_image:str

    status:str


    model_config = ConfigDict(from_attributes=True)



class BookingCreate(BaseModel):

    slot_id:int

    start_time:datetime

    end_time:datetime

    @model_validator(mode="after")
    def end_time_must_follow_start_time(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")

        return self



class BookingResponse(BaseModel):

    id:int

    user_id:int

    slot_id:int

    start_time:datetime

    end_time:datetime

    status:str
    hold_amount: Decimal = Decimal(0)
    refund_amount: Decimal = Decimal(0)
    payment_status: str = "HELD"
    cancellation_reason: str | None = None

    qr_code: QRCodeResponse | None = None
    slot: BookingSlotSummary | None = None
    parking_session: ParkingSessionSummary | None = None


    model_config = ConfigDict(from_attributes=True)
