import json
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from app.config.settings import settings


@lru_cache
def _local_vehicle_detector():
    from app.ai.yolo_detector import VehicleDetector

    return VehicleDetector()


def _local_image(image_key: str):
    import cv2

    image_path = Path(__file__).resolve().parents[2] / "static" / image_key
    frame = cv2.imread(str(image_path))
    if frame is None:
        raise HTTPException(status_code=404, detail="Image was not found")
    return frame


def _invoke_aws_ai(image_key: str, task: str) -> dict:
    if not settings.AI_FUNCTION_NAME or not settings.S3_BUCKET:
        raise HTTPException(status_code=501, detail="AWS image recognition is not configured")

    import boto3
    from botocore.config import Config

    try:
        response = boto3.client(
            "lambda",
            region_name=settings.AWS_REGION,
            config=Config(
                connect_timeout=settings.AWS_CHECK_TIMEOUT_SECONDS,
                read_timeout=max(settings.AWS_CHECK_TIMEOUT_SECONDS, 20),
                retries={"max_attempts": 1},
            ),
        ).invoke(
            FunctionName=settings.AI_FUNCTION_NAME,
            InvocationType="RequestResponse",
            Payload=json.dumps(
                {
                    "request_id": str(uuid4()),
                    "image_bucket": settings.S3_BUCKET,
                    "image_key": image_key,
                    "task": task,
                }
            ).encode(),
        )
    except Exception as exc:
        raise HTTPException(status_code=504, detail="Image recognition service is unavailable") from exc
    if response.get("FunctionError"):
        raise HTTPException(status_code=502, detail="Image recognition failed")
    result = json.loads(response["Payload"].read())
    if not result.get("success"):
        raise HTTPException(status_code=422, detail="Image could not be recognized")
    return result


def recognize_slot_occupancy(image_key: str) -> tuple[bool, float | None]:
    if settings.STORAGE_PROVIDER.lower() == "local":
        detections = _local_vehicle_detector().detect(_local_image(image_key))
        if not detections:
            return False, 0.0
        confidence = max(float(item["confidence"]) for item in detections)
        return True, confidence

    result = _invoke_aws_ai(image_key, "SLOT_OCCUPANCY")
    confidence = result.get("confidence")
    return bool(result.get("occupied")), float(confidence) if confidence is not None else None
