from datetime import datetime, timedelta

from jose import jwt, JWTError
from passlib.context import CryptContext

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer


from app.config.settings import (
    SECRET_KEY,
    ALGORITHM,
    ACCESS_TOKEN_EXPIRE_MINUTES,
    REFRESH_TOKEN_EXPIRE_DAYS,
)



pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)



oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login"
)



# =========================
# Password
# =========================

def hash_password(password: str):

    return pwd_context.hash(password)



def verify_password(
    plain_password,
    hashed_password
):

    return pwd_context.verify(
        plain_password,
        hashed_password
    )



# =========================
# JWT
# =========================

def create_access_token(
    data: dict
):

    expire = datetime.utcnow() + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = data.copy()

    payload.update(
        {
            "exp": expire
        }
    )


    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


    return token


def create_refresh_token(data: dict):
    payload = data.copy()
    payload.update(
        {
            "exp": datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
            "token_type": "refresh",
        }
    )
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_refresh_token(token: str) -> dict:
    credentials_exception = HTTPException(
        status_code=401,
        detail="Refresh token is invalid or expired",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("token_type") != "refresh" or payload.get("sub") is None:
            raise credentials_exception
        return payload
    except JWTError as exc:
        raise credentials_exception from exc



# =========================
# Authentication
# =========================

def get_current_user(
    token: str = Depends(oauth2_scheme)
):

    credentials_exception = HTTPException(
        status_code=401,
        detail="Invalid authentication credentials",
        headers={
            "WWW-Authenticate": "Bearer"
        }
    )


    try:

        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )


        user_id = payload.get(
            "sub"
        )


        email = payload.get(
            "email"
        )


        role = payload.get(
            "role"
        )


        if user_id is None:

            raise credentials_exception



        return {
            "id": user_id,
            "email": email,
            "role": role
        }



    except JWTError:

        raise credentials_exception




# =========================
# Authorization
# =========================

def require_admin(
    current_user = Depends(get_current_user)
):

    if current_user["role"] != "ADMIN":

        raise HTTPException(
            status_code=403,
            detail="Admin permission required"
        )


    return current_user
