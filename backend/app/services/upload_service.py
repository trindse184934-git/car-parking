from uuid import uuid4

from fastapi import HTTPException

from app.config.settings import settings


def build_upload_key(user_id: int, category: str, content_type: str) -> str:
    extension = "jpg" if content_type == "image/jpeg" else "png"
    prefix = "plates" if category == "plate" else "slot-observations"
    return f"{prefix}/{user_id}/{uuid4()}.{extension}"


def create_presigned_upload(user_id: int, category: str, content_type: str) -> dict:
    if settings.STORAGE_PROVIDER.lower() != "s3" or not settings.S3_BUCKET:
        raise HTTPException(status_code=501, detail="S3 uploads are not configured")

    import boto3

    key = build_upload_key(user_id, category, content_type)
    try:
        url = boto3.client("s3", region_name=settings.AWS_REGION).generate_presigned_url(
            "put_object",
            Params={
                "Bucket": settings.S3_BUCKET,
                "Key": key,
                "ContentType": content_type,
            },
            ExpiresIn=settings.PRESIGNED_UPLOAD_EXPIRE_SECONDS,
            HttpMethod="PUT",
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="S3 upload service is unavailable") from exc
    return {
        "key": key,
        "upload_url": url,
        "expires_in": settings.PRESIGNED_UPLOAD_EXPIRE_SECONDS,
    }
