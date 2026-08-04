from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    APP_NAME: str = "Smart Parking System"


    DATABASE_URL: str = (
        "postgresql://postgres:postgres@localhost:5433/smart_parking"
    )

    DATABASE_SECRET_ARN: str | None = None

    DATABASE_HOST: str | None = None

    DATABASE_PROXY_HOST: str | None = None

    DATABASE_NAME: str = "smart_parking"

    DATABASE_PORT: int = 5432


    SECRET_KEY: str = (
        "smart-parking-secret-key"
    )


    ALGORITHM: str = "HS256"


    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    SIMULATED_HOLD_AMOUNT: int = 20_000

    SIMULATED_HOURLY_RATE: int = 10_000

    MAX_PENDING_BOOKINGS: int = 2

    NO_SHOW_GRACE_MINUTES: int = 30

    BOOKING_BLOCK_HOURS: int = 24

    STORAGE_PROVIDER: str = "local"

    S3_BUCKET: str | None = None

    AWS_REGION: str = "ap-southeast-1"

    COGNITO_USER_POOL_ID: str | None = None

    COGNITO_APP_CLIENT_ID: str | None = None

    COGNITO_ENABLED: bool | None = None

    AI_FUNCTION_NAME: str | None = None

    YOLO_MODEL_NAME: str = "yolov8n.pt"

    AWS_CHECK_TIMEOUT_SECONDS: int = 3

    PRESIGNED_UPLOAD_EXPIRE_SECONDS: int = 300

    CORS_ORIGINS: str = "http://localhost:3000"



    model_config = SettingsConfigDict(env_file=".env")



settings = Settings()


SECRET_KEY = settings.SECRET_KEY

ALGORITHM = settings.ALGORITHM

ACCESS_TOKEN_EXPIRE_MINUTES = (
    settings.ACCESS_TOKEN_EXPIRE_MINUTES
)

REFRESH_TOKEN_EXPIRE_DAYS = settings.REFRESH_TOKEN_EXPIRE_DAYS
