import sys
import types

import pytest
from fastapi import HTTPException

from app.config.settings import settings
from app.services import ai_service, upload_service
from app.services.admin_service import check_aws_integration


class FakeVehicleDetector:
    def __init__(self, detections):
        self.detections = detections

    def detect(self, image):
        return self.detections


def test_local_slot_camera_uses_vehicle_detector(monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_PROVIDER", "local")
    monkeypatch.setattr(ai_service, "_local_image", lambda key: object())
    monkeypatch.setattr(
        ai_service,
        "_local_vehicle_detector",
        lambda: FakeVehicleDetector([{"class": "car", "confidence": 0.91}]),
    )

    occupied, confidence = ai_service.recognize_slot_occupancy("slot-observations/a.jpg")

    assert occupied is True
    assert confidence == 0.91


def test_unconfigured_aws_health_check_is_safe(monkeypatch):
    monkeypatch.setattr(settings, "S3_BUCKET", None)

    result = check_aws_integration("s3")

    assert result["configured"] is False
    assert result["connected"] is False
    assert "key" not in str(result).lower()


def test_slot_camera_ai_timeout_becomes_gateway_timeout(monkeypatch):
    class FailingLambda:
        def invoke(self, **kwargs):
            raise TimeoutError("network timeout")

    fake_boto3 = types.SimpleNamespace(client=lambda *args, **kwargs: FailingLambda())
    fake_config_module = types.ModuleType("botocore.config")
    fake_config_module.Config = lambda **kwargs: kwargs
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setitem(sys.modules, "botocore.config", fake_config_module)
    monkeypatch.setattr(settings, "AI_FUNCTION_NAME", "ai-function")
    monkeypatch.setattr(settings, "S3_BUCKET", "images")

    with pytest.raises(HTTPException) as error:
        ai_service._invoke_aws_ai("slot-observations/1.jpg", "SLOT_OCCUPANCY")

    assert error.value.status_code == 504


def test_s3_presign_failure_becomes_service_unavailable(monkeypatch):
    class FailingS3:
        def generate_presigned_url(self, *args, **kwargs):
            raise ConnectionError("S3 unavailable")

    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(client=lambda *args, **kwargs: FailingS3()))
    monkeypatch.setattr(settings, "STORAGE_PROVIDER", "s3")
    monkeypatch.setattr(settings, "S3_BUCKET", "images")

    with pytest.raises(HTTPException) as error:
        upload_service.create_presigned_upload(1, "plate", "image/jpeg")

    assert error.value.status_code == 503
