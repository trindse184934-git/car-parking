from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.audit_log import AuditLog
from app.models.system_setting import SystemSetting


AWS_RUNTIME_KEYS = {
    "storage_provider": "STORAGE_PROVIDER",
    "aws_region": "AWS_REGION",
    "s3_bucket": "S3_BUCKET",
    "cognito_enabled": "COGNITO_ENABLED",
    "cognito_user_pool_id": "COGNITO_USER_POOL_ID",
    "cognito_app_client_id": "COGNITO_APP_CLIENT_ID",
    "ai_function_name": "AI_FUNCTION_NAME",
    "database_secret_arn": "DATABASE_SECRET_ARN",
    "database_host": "DATABASE_HOST",
    "database_proxy_host": "DATABASE_PROXY_HOST",
    "database_name": "DATABASE_NAME",
    "database_port": "DATABASE_PORT",
}


def _deserialize(key: str, value: str | None):
    if key == "cognito_enabled":
        return None if value is None else value.lower() == "true"
    if key == "database_port":
        return int(value) if value else settings.DATABASE_PORT
    return value


def load_aws_storage_settings(db: Session) -> dict[str, str | int | bool | None]:
    stored = {
        item.key: item.value
        for item in db.query(SystemSetting).filter(SystemSetting.key.in_(AWS_RUNTIME_KEYS)).all()
    }
    values = {
        key: _deserialize(key, stored[key]) if key in stored else getattr(settings, attribute)
        for key, attribute in AWS_RUNTIME_KEYS.items()
    }
    for key, attribute in AWS_RUNTIME_KEYS.items():
        setattr(settings, attribute, values[key])
    return values


def sync_aws_runtime_settings(
    db: Session,
    *,
    overrides: dict[str, str | int | bool | None] | None = None,
) -> dict[str, str | int | bool | None]:
    """Replace persisted AWS references with this process's environment values."""
    values = {
        key: getattr(settings, attribute)
        for key, attribute in AWS_RUNTIME_KEYS.items()
    }
    for key, value in (overrides or {}).items():
        if key not in AWS_RUNTIME_KEYS:
            raise ValueError(f"Unsupported AWS runtime setting: {key}")
        values[key] = value
    for key, value in values.items():
        record = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if not record:
            record = SystemSetting(key=key)
            db.add(record)
        record.value = str(value).lower() if isinstance(value, bool) else (str(value) if value is not None else None)
        record.updated_by = None
    db.commit()
    return values


def save_aws_storage_settings(
    db: Session,
    *,
    storage_provider: str,
    aws_region: str,
    s3_bucket: str | None,
    admin_user_id: int,
) -> dict[str, str | None]:
    provider = storage_provider.strip().lower()
    bucket = (s3_bucket or "").strip() or None
    region = aws_region.strip()
    if provider not in {"local", "s3"}:
        raise HTTPException(status_code=422, detail="Storage provider must be local or s3")
    if provider == "s3" and not bucket:
        raise HTTPException(status_code=422, detail="S3 bucket is required when S3 storage is enabled")

    values = {"storage_provider": provider, "aws_region": region, "s3_bucket": bucket}
    previous = load_aws_storage_settings(db)
    for key, value in values.items():
        record = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if not record:
            record = SystemSetting(key=key)
            db.add(record)
        record.value = value
        record.updated_by = admin_user_id
    db.add(
        AuditLog(
            actor_user_id=admin_user_id,
            entity_type="SYSTEM_SETTING",
            entity_id=0,
            action="AWS_STORAGE_SETTINGS_UPDATED",
            previous_status=f"{previous['storage_provider']}:{previous['s3_bucket'] or '-'}",
            next_status=f"{provider}:{bucket or '-'}",
            reason=f"AWS region {region}",
        )
    )
    db.commit()
    for key, attribute in AWS_RUNTIME_KEYS.items():
        if key not in values:
            continue
        setattr(settings, attribute, values[key])
    return values


def save_aws_service_settings(
    db: Session,
    *,
    values: dict,
    admin_user_id: int,
) -> None:
    pool_id = (values.get("cognito_user_pool_id") or "").strip() or None
    client_id = (values.get("cognito_app_client_id") or "").strip() or None
    if bool(pool_id) != bool(client_id):
        raise HTTPException(status_code=422, detail="Cognito User Pool ID and App Client ID must be configured together")
    if values.get("cognito_enabled") and not pool_id:
        raise HTTPException(status_code=422, detail="Configure Cognito IDs before enabling Cognito authentication")

    normalized = {
        "cognito_enabled": bool(values.get("cognito_enabled")),
        "cognito_user_pool_id": pool_id,
        "cognito_app_client_id": client_id,
        "ai_function_name": (values.get("ai_function_name") or "").strip() or None,
        "database_secret_arn": (values.get("database_secret_arn") or "").strip() or None,
        "database_host": (values.get("database_host") or "").strip() or None,
        "database_proxy_host": (values.get("database_proxy_host") or "").strip() or None,
        "database_name": (values.get("database_name") or "smart_parking").strip(),
        "database_port": int(values.get("database_port") or 5432),
    }
    previous = load_aws_storage_settings(db)
    for key, value in normalized.items():
        record = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if not record:
            record = SystemSetting(key=key)
            db.add(record)
        record.value = str(value).lower() if isinstance(value, bool) else (str(value) if value is not None else None)
        record.updated_by = admin_user_id
    db.add(
        AuditLog(
            actor_user_id=admin_user_id,
            entity_type="SYSTEM_SETTING",
            entity_id=0,
            action="AWS_SERVICE_SETTINGS_UPDATED",
            previous_status="COGNITO" if previous.get("cognito_enabled") else "LOCAL_AUTH",
            next_status="COGNITO" if normalized["cognito_enabled"] else "LOCAL_AUTH",
            reason="Updated non-secret AWS service references",
        )
    )
    db.commit()
    for key, attribute in AWS_RUNTIME_KEYS.items():
        if key in normalized:
            setattr(settings, attribute, normalized[key])

    from app.services.cognito_service import _jwks

    _jwks.cache_clear()
