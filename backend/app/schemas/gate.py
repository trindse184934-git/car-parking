from pydantic import BaseModel, Field, model_validator


class GateCheckInRequest(BaseModel):
    qr_token: str = Field(min_length=1)
    plate_number: str = Field(min_length=5, max_length=20)
    event_id: str = Field(min_length=1, max_length=128)
    image_key: str = Field(min_length=1)
    camera_id: str | None = Field(default=None, max_length=128)


class GateCheckOutRequest(BaseModel):
    qr_token: str = Field(min_length=1)
    event_id: str = Field(min_length=1, max_length=128)
    confirmed: bool
    plate_number: str | None = Field(default=None, min_length=5, max_length=20)
    image_key: str | None = Field(default=None, min_length=1)
    camera_id: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def require_exit_evidence_when_confirmed(self):
        if self.confirmed and (not self.plate_number or not self.image_key):
            raise ValueError("Checkout confirmation requires an exit plate number and image")
        return self


class GateResponse(BaseModel):
    session_id: int
    booking_id: int
    slot_id: int
    status: str
    plate_number: str
    match_result: str | None = None
    decision: str
    confidence: float | None = None
    image_key: str | None = None


class GateCheckoutPreviewResponse(BaseModel):
    session_id: int
    booking_id: int
    slot_id: int
    status: str
    entry_plate_number: str
    entry_image_key: str
    entry_at: str
