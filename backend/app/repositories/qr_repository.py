from sqlalchemy.orm import Session
from datetime import datetime

from app.models.qr_code import QRCode



def create_qr(
    db:Session,
    booking_id:int,
    token:str,
    image:str,
    expires_at: datetime | None = None,
    commit: bool = True
):


    qr = QRCode(

        booking_id=booking_id,

        qr_token=token,

        qr_image=image,

        status="PENDING",

        expires_at=expires_at

    )


    db.add(qr)

    if commit:
        db.commit()
        db.refresh(qr)
    else:
        db.flush()


    return qr
