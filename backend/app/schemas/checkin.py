from pydantic import BaseModel


class QRCheckInRequest(BaseModel):

    qr_token:str



class CheckInResponse(BaseModel):

    message:str

    booking_id:int

    slot_id:int

    vehicle_id:int