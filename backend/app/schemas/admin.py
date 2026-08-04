from pydantic import BaseModel, Field


class SessionOverrideRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    corrected_plate_number: str | None = Field(default=None, min_length=5, max_length=20)
