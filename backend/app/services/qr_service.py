import qrcode
import uuid
from io import BytesIO

from app.services.storage_service import get_storage


def generate_qr_token():

    return str(uuid.uuid4())



def create_qr_image(token:str):
    img = qrcode.make(token)
    output = BytesIO()
    img.save(
        output,
        format="PNG",
    )
    return get_storage().save_bytes(
        f"qrcodes/{token}.png",
        output.getvalue(),
        "image/png",
    )
