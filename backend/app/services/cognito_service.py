import json
from functools import lru_cache
from urllib.request import urlopen

from fastapi import HTTPException
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.models.user import User


def cognito_enabled() -> bool:
    if settings.COGNITO_ENABLED is not None:
        return settings.COGNITO_ENABLED
    return bool(settings.COGNITO_USER_POOL_ID)


def _issuer() -> str:
    return (
        f"https://cognito-idp.{settings.AWS_REGION}.amazonaws.com/"
        f"{settings.COGNITO_USER_POOL_ID}"
    )


@lru_cache(maxsize=1)
def _jwks() -> dict:
    if not settings.COGNITO_USER_POOL_ID:
        raise RuntimeError("Cognito is not configured")
    with urlopen(f"{_issuer()}/.well-known/jwks.json", timeout=5) as response:
        return json.load(response)


def validate_cognito_token(token: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
        key = next(key for key in _jwks()["keys"] if key["kid"] == header["kid"])
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=_issuer(),
            options={"verify_aud": False},
        )
    except (JWTError, KeyError, StopIteration, ValueError, OSError) as error:
        raise HTTPException(status_code=401, detail="Could not validate Cognito token") from error

    token_use = claims.get("token_use")
    expected_client = claims.get("aud") if token_use == "id" else claims.get("client_id")
    if token_use not in {"id", "access"} or (
        settings.COGNITO_APP_CLIENT_ID
        and expected_client != settings.COGNITO_APP_CLIENT_ID
    ):
        raise HTTPException(status_code=401, detail="Cognito token is not for this application")
    return claims


def synchronize_cognito_user(db: Session, claims: dict) -> User:
    cognito_sub = claims.get("sub")
    if not cognito_sub:
        raise HTTPException(status_code=401, detail="Cognito token has no subject")

    email = claims.get("email") or f"{cognito_sub}@cognito.local"
    groups = claims.get("cognito:groups", [])
    if isinstance(groups, str):
        groups = [groups]
    role = "ADMIN" if "ADMIN" in groups else "USER"

    user = db.query(User).filter(User.cognito_sub == cognito_sub).first()
    if not user:
        user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            password="COGNITO_MANAGED",
            role=role,
            cognito_sub=cognito_sub,
        )
        db.add(user)
    else:
        user.cognito_sub = cognito_sub
        user.role = role
    db.commit()
    db.refresh(user)
    return user
