import json
from urllib.parse import quote_plus

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config.settings import settings

def get_database_url() -> str:
    if not settings.DATABASE_SECRET_ARN:
        return settings.DATABASE_URL

    import boto3

    secret_value = boto3.client("secretsmanager").get_secret_value(
        SecretId=settings.DATABASE_SECRET_ARN
    )
    secret = json.loads(secret_value["SecretString"])
    host = settings.DATABASE_HOST or settings.DATABASE_PROXY_HOST or secret["host"]
    username = quote_plus(secret["username"])
    password = quote_plus(secret["password"])
    return (
        f"postgresql://{username}:{password}@{host}:"
        f"{settings.DATABASE_PORT}/{settings.DATABASE_NAME}"
    )


engine = create_engine(
    get_database_url(),
    pool_pre_ping=True
)


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)
