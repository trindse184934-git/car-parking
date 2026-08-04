from app.database.database import SessionLocal
from app.services.system_setting_service import sync_aws_runtime_settings


def main() -> None:
    db = SessionLocal()
    try:
        values = sync_aws_runtime_settings(db)
        configured = ", ".join(key for key, value in values.items() if value not in (None, ""))
        print(f"AWS configuration synchronized: {configured}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
