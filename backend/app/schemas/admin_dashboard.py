from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DashboardResponse(BaseModel):
    slot_counts: dict[str, int]
    active_sessions: int
    review_required_sessions: int
    simulated_revenue: Decimal
    simulated_refunds: Decimal = Decimal(0)
    simulated_additional: Decimal = Decimal(0)
    violation_count: int = 0


class AwsIntegrationStatusResponse(BaseModel):
    region: str
    storage_provider: str
    s3_bucket: str | None = None
    s3_configured: bool
    cognito_enabled: bool = False
    cognito_user_pool_id: str | None = None
    cognito_app_client_id: str | None = None
    cognito_configured: bool
    database_secret_arn: str | None = None
    database_host: str | None = None
    database_proxy_host: str | None = None
    database_name: str = "smart_parking"
    database_port: int = 5432
    rds_secret_configured: bool
    rds_database_configured: bool
    rds_proxy_configured: bool = False
    ai_function_name: str | None = None
    ai_function_configured: bool
    credential_storage: str


class AwsStorageSettingsUpdate(BaseModel):
    storage_provider: str = Field(pattern="^(local|s3)$")
    aws_region: str = Field(min_length=3, max_length=32)
    s3_bucket: str | None = Field(default=None, max_length=63)


class AwsServiceSettingsUpdate(BaseModel):
    cognito_enabled: bool = False
    cognito_user_pool_id: str | None = Field(default=None, max_length=128)
    cognito_app_client_id: str | None = Field(default=None, max_length=128)
    ai_function_name: str | None = Field(default=None, max_length=256)
    database_secret_arn: str | None = Field(default=None, max_length=512)
    database_host: str | None = Field(default=None, max_length=255)
    database_proxy_host: str | None = Field(default=None, max_length=255)
    database_name: str = Field(default="smart_parking", min_length=1, max_length=128)
    database_port: int = Field(default=5432, ge=1, le=65535)


class AwsIntegrationCheckResponse(BaseModel):
    service: str
    configured: bool
    connected: bool
    latency_ms: int
    message: str


class AdminFeeSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hold_amount: Decimal
    final_fee: Decimal
    refund_amount: Decimal
    additional_amount: Decimal
    currency: str
    status: str


class ParkingSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    booking_id: int
    user_id: int
    slot_id: int
    entry_plate_number: str
    exit_plate_number: str | None
    status: str
    match_result: str | None
    entry_at: datetime
    exit_at: datetime | None
    entry_image_key: str | None = None
    exit_image_key: str | None = None
    entry_confidence: Decimal | None = None
    exit_confidence: Decimal | None = None
    override_reason: str | None = None
    fee_summary: AdminFeeSummaryResponse | None = None


class GateEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: str
    event_type: str
    booking_id: int | None
    parking_session_id: int | None
    status: str
    camera_id: str | None
    image_key: str | None
    plate_number: str | None
    confidence: Decimal | None
    decision: str | None
    failure_reason: str | None
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None
    entity_type: str
    entity_id: int
    action: str
    previous_status: str | None
    next_status: str | None
    reason: str | None
    created_at: datetime


class RevenueResponse(BaseModel):
    hold_amount: Decimal
    final_fee: Decimal
    refund_amount: Decimal
    additional_amount: Decimal
    no_show_amount: Decimal
    currency: str = "VND"


class SlotObservationCreate(BaseModel):
    slot_id: int
    occupied: bool | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    image_key: str | None = None

    @model_validator(mode="after")
    def require_observation_or_image(self):
        if self.occupied is None and not self.image_key:
            raise ValueError("occupied or image_key is required")
        return self


class SlotObservationResponse(BaseModel):
    id: int
    slot_id: int
    occupied: bool
    confidence: Decimal | None
    expected_occupied: bool
    violation_detected: bool
    image_key: str | None = None
    observed_at: datetime | None = None
