from pathlib import Path

from fastapi import HTTPException

from app.config.settings import settings


class LocalStorage:
    def save_bytes(self, key: str, content: bytes, content_type: str) -> str:
        normalized_key = key.replace("\\", "/").lstrip("/")
        if ".." in normalized_key.split("/"):
            raise ValueError("Storage key cannot traverse directories")
        static_root = Path(__file__).resolve().parents[2] / "static"
        destination = static_root / normalized_key
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        return f"static/{normalized_key}"


class S3Storage:
    def save_bytes(self, key: str, content: bytes, content_type: str) -> str:
        if not settings.S3_BUCKET:
            raise HTTPException(status_code=500, detail="S3_BUCKET is not configured")
        import boto3

        boto3.client("s3").put_object(
            Bucket=settings.S3_BUCKET,
            Key=key,
            Body=content,
            ContentType=content_type,
        )
        return f"s3://{settings.S3_BUCKET}/{key}"


def get_storage():
    if settings.STORAGE_PROVIDER.lower() == "s3":
        return S3Storage()
    return LocalStorage()
