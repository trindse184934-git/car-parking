from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from time import perf_counter
import socket

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config.settings import settings

from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.fee_summary import FeeSummary
from app.models.gate_event import GateEvent
from app.models.parking_session import ParkingSession
from app.models.parking_slot import ParkingSlot
from app.models.slot_observation import SlotObservation
from app.services.system_setting_service import load_aws_storage_settings
from app.services.cognito_service import cognito_enabled


def get_dashboard(db: Session) -> dict:
    slot_counts = dict(db.query(ParkingSlot.status, func.count(ParkingSlot.id)).group_by(ParkingSlot.status).all())
    simulated_revenue = db.query(func.coalesce(func.sum(FeeSummary.final_fee), 0)).scalar()
    simulated_refunds = db.query(func.coalesce(func.sum(FeeSummary.refund_amount), 0)).scalar()
    simulated_additional = db.query(func.coalesce(func.sum(FeeSummary.additional_amount), 0)).scalar()
    violation_count = db.query(AuditLog).filter(AuditLog.action == "SLOT_OCCUPANCY_MISMATCH").count()
    return {
        "slot_counts": slot_counts,
        "active_sessions": db.query(ParkingSession).filter(ParkingSession.status == "ACTIVE").count(),
        "review_required_sessions": (
            db.query(ParkingSession)
            .filter(ParkingSession.status == "REVIEW_REQUIRED")
            .count()
        ),
        "simulated_revenue": Decimal(simulated_revenue),
        "simulated_refunds": Decimal(simulated_refunds),
        "simulated_additional": Decimal(simulated_additional),
        "violation_count": violation_count,
    }


def get_aws_integration_status(db: Session | None = None) -> dict:
    if db is not None:
        load_aws_storage_settings(db)
    return {
        "region": settings.AWS_REGION,
        "storage_provider": settings.STORAGE_PROVIDER,
        "s3_bucket": settings.S3_BUCKET,
        "s3_configured": bool(settings.S3_BUCKET),
        "cognito_enabled": cognito_enabled(),
        "cognito_user_pool_id": settings.COGNITO_USER_POOL_ID,
        "cognito_app_client_id": settings.COGNITO_APP_CLIENT_ID,
        "cognito_configured": bool(settings.COGNITO_USER_POOL_ID),
        "database_secret_arn": settings.DATABASE_SECRET_ARN,
        "database_host": settings.DATABASE_HOST,
        "database_proxy_host": settings.DATABASE_PROXY_HOST,
        "database_name": settings.DATABASE_NAME,
        "database_port": settings.DATABASE_PORT,
        "rds_secret_configured": bool(settings.DATABASE_SECRET_ARN),
        "rds_database_configured": bool(settings.DATABASE_HOST or settings.DATABASE_PROXY_HOST),
        "rds_proxy_configured": bool(settings.DATABASE_PROXY_HOST),
        "ai_function_name": settings.AI_FUNCTION_NAME,
        "ai_function_configured": bool(settings.AI_FUNCTION_NAME),
        "credential_storage": "AWS runtime role or local AWS CLI; never stored in this application",
    }


def check_aws_integration(service: str, db: Session | None = None) -> dict:
    if db is not None:
        load_aws_storage_settings(db)
    supported = {"s3", "cognito", "rds_secret", "rds_database", "ai"}
    if service not in supported:
        raise HTTPException(status_code=422, detail="Unsupported AWS service")

    configured = {
        "s3": bool(settings.S3_BUCKET),
        "cognito": bool(settings.COGNITO_USER_POOL_ID),
        "rds_secret": bool(settings.DATABASE_SECRET_ARN),
        "rds_database": bool(settings.DATABASE_HOST or settings.DATABASE_PROXY_HOST),
        "ai": bool(settings.AI_FUNCTION_NAME),
    }[service]
    started = perf_counter()
    if not configured:
        return {
            "service": service,
            "configured": False,
            "connected": False,
            "latency_ms": 0,
            "message": "Service is not configured",
        }

    try:
        if service == "rds_database":
            with socket.create_connection(
                (
                    settings.DATABASE_HOST or settings.DATABASE_PROXY_HOST,
                    settings.DATABASE_PORT,
                ),
                timeout=settings.AWS_CHECK_TIMEOUT_SECONDS,
            ):
                pass
        else:
            import boto3
            from botocore.config import Config

            config = Config(
                connect_timeout=settings.AWS_CHECK_TIMEOUT_SECONDS,
                read_timeout=settings.AWS_CHECK_TIMEOUT_SECONDS,
                retries={"max_attempts": 1},
            )
            if service == "s3":
                boto3.client("s3", region_name=settings.AWS_REGION, config=config).head_bucket(
                    Bucket=settings.S3_BUCKET
                )
            elif service == "cognito":
                boto3.client("cognito-idp", region_name=settings.AWS_REGION, config=config).describe_user_pool(
                    UserPoolId=settings.COGNITO_USER_POOL_ID
                )
            elif service == "rds_secret":
                boto3.client("secretsmanager", region_name=settings.AWS_REGION, config=config).describe_secret(
                    SecretId=settings.DATABASE_SECRET_ARN
                )
            elif service == "ai":
                boto3.client("lambda", region_name=settings.AWS_REGION, config=config).get_function_configuration(
                    FunctionName=settings.AI_FUNCTION_NAME
                )
        return {
            "service": service,
            "configured": True,
            "connected": True,
            "latency_ms": round((perf_counter() - started) * 1000),
            "message": "Connection succeeded",
        }
    except Exception as exc:
        return {
            "service": service,
            "configured": True,
            "connected": False,
            "latency_ms": round((perf_counter() - started) * 1000),
            "message": f"{type(exc).__name__}: connection failed",
        }


def list_sessions(db: Session, status: str | None = None) -> list[ParkingSession]:
    query = db.query(ParkingSession).order_by(ParkingSession.entry_at.desc())
    if status:
        query = query.filter(ParkingSession.status == status)
    return query.all()


def list_gate_events(db: Session, limit: int = 100) -> list[GateEvent]:
    return db.query(GateEvent).order_by(GateEvent.created_at.desc()).limit(limit).all()


def list_audit_logs(db: Session, limit: int = 100) -> list[AuditLog]:
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()


def get_revenue(db: Session, date_from: date | None = None, date_to: date | None = None) -> dict:
    fee_query = db.query(
        func.coalesce(func.sum(FeeSummary.hold_amount), 0),
        func.coalesce(func.sum(FeeSummary.final_fee), 0),
        func.coalesce(func.sum(FeeSummary.refund_amount), 0),
        func.coalesce(func.sum(FeeSummary.additional_amount), 0),
    ).join(ParkingSession, ParkingSession.id == FeeSummary.parking_session_id)
    no_show_query = db.query(Booking).filter(Booking.status == "EXPIRED")
    if date_from:
        lower = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        fee_query = fee_query.filter(ParkingSession.entry_at >= lower)
        no_show_query = no_show_query.filter(Booking.start_time >= lower)
    if date_to:
        upper = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
        fee_query = fee_query.filter(ParkingSession.entry_at < upper)
        no_show_query = no_show_query.filter(Booking.start_time < upper)
    fee = fee_query.one()
    no_show_count = no_show_query.count()
    return {
        "hold_amount": Decimal(fee[0]),
        "final_fee": Decimal(fee[1]),
        "refund_amount": Decimal(fee[2]),
        "additional_amount": Decimal(fee[3]),
        "no_show_amount": Decimal(no_show_count) * Decimal(settings.SIMULATED_HOLD_AMOUNT) / 2,
        "currency": "VND",
    }


def reject_session_review(db: Session, *, session_id: int, admin_user_id: int, reason: str) -> ParkingSession:
    session = db.get(ParkingSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Parking session not found")
    if session.status != "REVIEW_REQUIRED":
        raise HTTPException(status_code=409, detail="Parking session does not need review")
    db.add(
        AuditLog(
            actor_user_id=admin_user_id,
            entity_type="PARKING_SESSION",
            entity_id=session.id,
            action="GATE_EXIT_REJECTED",
            previous_status=session.status,
            next_status=session.status,
            reason=reason,
        )
    )
    db.commit()
    db.refresh(session)
    return session


def record_slot_observation(
    db: Session,
    *,
    slot_id: int,
    occupied: bool,
    confidence: float | None,
    image_key: str | None,
) -> tuple[SlotObservation, bool, bool]:
    slot = db.get(ParkingSlot, slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found")

    expected_occupied = slot.status == "OCCUPIED"
    violation_detected = occupied != expected_occupied
    observation = SlotObservation(
        slot_id=slot.id,
        occupied=occupied,
        confidence=confidence,
        image_key=image_key,
    )
    db.add(observation)
    if violation_detected:
        db.add(
            AuditLog(
                entity_type="PARKING_SLOT",
                entity_id=slot.id,
                action="SLOT_OCCUPANCY_MISMATCH",
                reason=f"Expected occupied={expected_occupied}, observed occupied={occupied}",
            )
        )
    db.commit()
    db.refresh(observation)
    return observation, expected_occupied, violation_detected
