from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.models.audit_log import AuditLog
from app.models.booking import Booking
from app.models.fee_summary import FeeSummary
from app.models.parking_lot import ParkingLot
from app.models.parking_session import ParkingSession
from app.models.parking_slot import ParkingSlot
from app.models.user import User
from app.config.settings import settings
from app.services.admin_service import (
    get_aws_integration_status,
    get_dashboard,
    record_slot_observation,
    reject_session_review,
    get_revenue,
)
from app.services.system_setting_service import (
    load_aws_storage_settings,
    save_aws_service_settings,
    save_aws_storage_settings,
    sync_aws_runtime_settings,
)


def test_dashboard_returns_slot_session_review_and_revenue_metrics(db):
    user = User(email="driver@example.com", password="hash", role="USER")
    lot = ParkingLot(name="Workshop lot", location="Gate A", total_slots=3)
    slots = [
        ParkingSlot(lot=lot, slot_number="A1", status="AVAILABLE"),
        ParkingSlot(lot=lot, slot_number="A2", status="OCCUPIED"),
        ParkingSlot(lot=lot, slot_number="A3", status="OCCUPIED"),
    ]
    db.add_all([user, lot, *slots])
    db.flush()
    bookings = [
        Booking(user_id=user.id, slot_id=slot.id, start_time=datetime.now(timezone.utc), end_time=datetime.now(timezone.utc), status="ACTIVE")
        for slot in slots[1:]
    ]
    db.add_all(bookings)
    db.flush()
    active_session = ParkingSession(
        booking_id=bookings[0].id,
        user_id=user.id,
        slot_id=slots[1].id,
        entry_plate_number="51A12345",
        status="ACTIVE",
    )
    review_session = ParkingSession(
        booking_id=bookings[1].id,
        user_id=user.id,
        slot_id=slots[2].id,
        entry_plate_number="30F99999",
        status="REVIEW_REQUIRED",
    )
    db.add_all([active_session, review_session])
    db.flush()
    db.add(FeeSummary(parking_session_id=active_session.id, final_fee=Decimal("25000")))
    db.commit()

    dashboard = get_dashboard(db)

    assert dashboard["slot_counts"] == {"AVAILABLE": 1, "OCCUPIED": 2}
    assert dashboard["active_sessions"] == 1
    assert dashboard["review_required_sessions"] == 1
    assert dashboard["simulated_revenue"] == Decimal("25000")


def test_slot_observation_records_audit_when_camera_disagrees_with_slot_state(db):
    lot = ParkingLot(name="Workshop lot", location="Gate A", total_slots=1)
    slot = ParkingSlot(lot=lot, slot_number="A1", status="AVAILABLE")
    db.add_all([lot, slot])
    db.commit()

    observation, expected_occupied, violation_detected = record_slot_observation(
        db,
        slot_id=slot.id,
        occupied=True,
        confidence=0.91,
        image_key="slot-observations/1/A1.jpg",
    )

    assert observation.occupied is True
    assert observation.slot.id == slot.id
    assert expected_occupied is False
    assert violation_detected is True
    assert db.query(AuditLog).filter(AuditLog.action == "SLOT_OCCUPANCY_MISMATCH").count() == 1


def test_aws_integration_status_never_returns_aws_credentials():
    status = get_aws_integration_status()

    assert status["region"] == "ap-southeast-1"
    assert status["credential_storage"].startswith("AWS runtime role")
    assert "access_key" not in status
    assert "secret" not in status


def test_admin_storage_settings_persist_and_apply_without_storing_credentials(db, monkeypatch):
    monkeypatch.setattr(settings, "STORAGE_PROVIDER", "local")
    monkeypatch.setattr(settings, "AWS_REGION", "ap-southeast-1")
    monkeypatch.setattr(settings, "S3_BUCKET", None)
    admin = User(email="settings-admin@example.com", password="hash", role="ADMIN")
    db.add(admin)
    db.commit()

    save_aws_storage_settings(
        db,
        storage_provider="s3",
        aws_region="ap-southeast-1",
        s3_bucket="smart-parking-images",
        admin_user_id=admin.id,
    )
    values = load_aws_storage_settings(db)

    assert values["storage_provider"] == "s3"
    assert values["aws_region"] == "ap-southeast-1"
    assert values["s3_bucket"] == "smart-parking-images"
    assert settings.STORAGE_PROVIDER == "s3"
    assert settings.S3_BUCKET == "smart-parking-images"
    assert db.query(AuditLog).filter(AuditLog.action == "AWS_STORAGE_SETTINGS_UPDATED").count() == 1


def test_admin_can_persist_non_secret_aws_service_references(db, monkeypatch):
    monkeypatch.setattr(settings, "COGNITO_ENABLED", None)
    monkeypatch.setattr(settings, "COGNITO_USER_POOL_ID", None)
    monkeypatch.setattr(settings, "COGNITO_APP_CLIENT_ID", None)
    monkeypatch.setattr(settings, "AI_FUNCTION_NAME", None)
    monkeypatch.setattr(settings, "DATABASE_SECRET_ARN", None)
    monkeypatch.setattr(settings, "DATABASE_HOST", None)
    monkeypatch.setattr(settings, "DATABASE_PROXY_HOST", None)
    admin = User(email="aws-settings-admin@example.com", password="hash", role="ADMIN")
    db.add(admin)
    db.commit()

    save_aws_service_settings(
        db,
        admin_user_id=admin.id,
        values={
            "cognito_enabled": False,
            "cognito_user_pool_id": "ap-southeast-1_workshop",
            "cognito_app_client_id": "workshop-client",
            "ai_function_name": "SmartParking-SlotOccupancy",
            "database_secret_arn": "arn:aws:secretsmanager:ap-southeast-1:123:secret:rds",
            "database_host": "parking.cluster.example",
            "database_proxy_host": "parking.proxy.example",
            "database_name": "smart_parking",
            "database_port": 5432,
        },
    )
    values = load_aws_storage_settings(db)

    assert values["cognito_enabled"] is False
    assert values["cognito_user_pool_id"] == "ap-southeast-1_workshop"
    assert values["ai_function_name"] == "SmartParking-SlotOccupancy"
    assert values["database_proxy_host"] == "parking.proxy.example"
    assert db.query(AuditLog).filter(AuditLog.action == "AWS_SERVICE_SETTINGS_UPDATED").count() == 1


def test_deploy_sync_replaces_stale_aws_references_from_environment(db, monkeypatch):
    from app.models.system_setting import SystemSetting

    db.add(SystemSetting(key="s3_bucket", value="stale-bucket"))
    db.commit()
    monkeypatch.setattr(settings, "STORAGE_PROVIDER", "local")
    monkeypatch.setattr(settings, "S3_BUCKET", "current-workshop-bucket")
    monkeypatch.setattr(settings, "COGNITO_ENABLED", False)
    monkeypatch.setattr(settings, "COGNITO_USER_POOL_ID", "ap-southeast-1_current")
    monkeypatch.setattr(settings, "DATABASE_SECRET_ARN", None)
    monkeypatch.setattr(settings, "DATABASE_HOST", None)

    sync_aws_runtime_settings(
        db,
        overrides={
            "database_secret_arn": "arn:aws:secretsmanager:ap-southeast-1:123:secret:rds",
            "database_host": "current-rds.example.com",
        },
    )
    values = load_aws_storage_settings(db)

    assert values["storage_provider"] == "local"
    assert values["s3_bucket"] == "current-workshop-bucket"
    assert values["cognito_enabled"] is False
    assert values["cognito_user_pool_id"] == "ap-southeast-1_current"
    assert values["database_secret_arn"].startswith("arn:aws:secretsmanager")
    assert values["database_host"] == "current-rds.example.com"


def test_revenue_breakdown_includes_refunds_and_additional_amounts(db):
    user = User(email="revenue@example.com", password="hash", role="USER")
    lot = ParkingLot(name="Lot", location="Gate", total_slots=1)
    slot = ParkingSlot(lot=lot, slot_number="A1", status="AVAILABLE")
    db.add_all([user, lot, slot])
    db.flush()
    booking = Booking(user_id=user.id, slot_id=slot.id, start_time=datetime.now(timezone.utc), end_time=datetime.now(timezone.utc), status="CLOSED")
    db.add(booking)
    db.flush()
    session = ParkingSession(booking_id=booking.id, user_id=user.id, slot_id=slot.id, entry_plate_number="51A12345", status="CLOSED")
    db.add(session)
    db.flush()
    db.add(FeeSummary(parking_session_id=session.id, hold_amount=Decimal("20000"), final_fee=Decimal("30000"), refund_amount=Decimal("0"), additional_amount=Decimal("10000")))
    db.commit()

    result = get_revenue(db)

    assert result["hold_amount"] == Decimal("20000")
    assert result["final_fee"] == Decimal("30000")
    assert result["additional_amount"] == Decimal("10000")


def test_revenue_can_be_filtered_by_date(db):
    user = User(email="filtered@example.com", password="hash", role="USER")
    lot = ParkingLot(name="Lot", location="Gate", total_slots=1)
    slot = ParkingSlot(lot=lot, slot_number="A1", status="AVAILABLE")
    db.add_all([user, lot, slot])
    db.flush()
    booking = Booking(user_id=user.id, slot_id=slot.id, start_time=datetime.now(timezone.utc) - timedelta(days=5), end_time=datetime.now(timezone.utc), status="CLOSED")
    db.add(booking)
    db.flush()
    session = ParkingSession(booking_id=booking.id, user_id=user.id, slot_id=slot.id, entry_plate_number="51A12345", status="CLOSED", entry_at=datetime.now(timezone.utc) - timedelta(days=5))
    db.add(session)
    db.flush()
    db.add(FeeSummary(parking_session_id=session.id, final_fee=Decimal("30000")))
    db.commit()

    result = get_revenue(db, date_from=date.today())

    assert result["final_fee"] == Decimal("0")


def test_reject_review_keeps_gate_closed_and_records_reason(db):
    user = User(email="review@example.com", password="hash", role="USER")
    admin = User(email="admin@example.com", password="hash", role="ADMIN")
    lot = ParkingLot(name="Lot", location="Gate", total_slots=1)
    slot = ParkingSlot(lot=lot, slot_number="A1", status="OCCUPIED")
    db.add_all([user, admin, lot, slot])
    db.flush()
    booking = Booking(user_id=user.id, slot_id=slot.id, start_time=datetime.now(timezone.utc), end_time=datetime.now(timezone.utc), status="ACTIVE")
    db.add(booking)
    db.flush()
    session = ParkingSession(booking_id=booking.id, user_id=user.id, slot_id=slot.id, entry_plate_number="51A12345", status="REVIEW_REQUIRED")
    db.add(session)
    db.commit()

    rejected = reject_session_review(db, session_id=session.id, admin_user_id=admin.id, reason="Biển số không trùng giấy tờ")

    assert rejected.status == "REVIEW_REQUIRED"
    audit = db.query(AuditLog).filter(AuditLog.action == "GATE_EXIT_REJECTED").one()
    assert audit.reason == "Biển số không trùng giấy tờ"
