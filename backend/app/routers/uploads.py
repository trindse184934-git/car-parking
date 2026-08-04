from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.dependencies.auth import get_current_user
from app.schemas.upload import LocalUploadResponse, UploadPresignRequest, UploadPresignResponse, UploadViewResponse
from app.services.storage_service import get_storage
from app.services.upload_service import build_upload_key, create_presigned_upload
from app.config.settings import settings
from app.services.system_setting_service import load_aws_storage_settings


router = APIRouter(prefix="/uploads", tags=["Uploads"])


@router.get("/view-url", response_model=UploadViewResponse)
def view_upload(key: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    load_aws_storage_settings(db)
    normalized = key.replace("\\", "/").lstrip("/")
    if ".." in normalized.split("/"):
        raise HTTPException(status_code=422, detail="Invalid storage key")
    if settings.STORAGE_PROVIDER.lower() == "local":
        if normalized.startswith("static/"):
            normalized = normalized[7:]
        return {"image_url": f"/static/{normalized}", "expires_in": None}
    if not settings.S3_BUCKET:
        raise HTTPException(status_code=503, detail="S3 is not configured")
    import boto3
    url = boto3.client("s3").generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.S3_BUCKET, "Key": normalized},
        ExpiresIn=settings.PRESIGNED_UPLOAD_EXPIRE_SECONDS,
    )
    return {"image_url": url, "expires_in": settings.PRESIGNED_UPLOAD_EXPIRE_SECONDS}


@router.post("/presign", response_model=UploadPresignResponse)
def presign_upload(
    data: UploadPresignRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    load_aws_storage_settings(db)
    return create_presigned_upload(user.id, data.category, data.content_type)


@router.post("/local", response_model=LocalUploadResponse)
async def local_upload(
    category: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    load_aws_storage_settings(db)
    if category not in {"plate", "slot"}:
        raise HTTPException(status_code=422, detail="Unsupported upload category")
    if file.content_type not in {"image/jpeg", "image/png"}:
        raise HTTPException(status_code=415, detail="Only JPEG and PNG images are accepted")
    content = await file.read()
    if not content or len(content) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be between 1 byte and 8 MB")
    key = build_upload_key(user.id, category, file.content_type)
    get_storage().save_bytes(key, content, file.content_type)
    image_url = f"/static/{key}" if settings.STORAGE_PROVIDER.lower() == "local" else f"/uploads/view-url?key={key}"
    return {"key": key, "image_url": image_url, "content_type": file.content_type}
