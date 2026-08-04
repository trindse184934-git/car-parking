from typing import Literal

from pydantic import BaseModel


class UploadPresignRequest(BaseModel):
    category: Literal["plate", "slot"]
    content_type: Literal["image/jpeg", "image/png"]


class UploadPresignResponse(BaseModel):
    key: str
    upload_url: str
    expires_in: int


class LocalUploadResponse(BaseModel):
    key: str
    image_url: str
    content_type: str


class UploadViewResponse(BaseModel):
    image_url: str
    expires_in: int | None = None
