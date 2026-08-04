from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer

from sqlalchemy.orm import Session

from jose import jwt, JWTError


from app.database.session import get_db

from app.repositories.user_repository import (
    get_user_by_id
)

from app.config.settings import (
    SECRET_KEY,
    ALGORITHM
)
from app.services.cognito_service import cognito_enabled, synchronize_cognito_user, validate_cognito_token
from app.services.system_setting_service import load_aws_storage_settings



oauth2_scheme = HTTPBearer()



def get_current_user(
    credentials = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    load_aws_storage_settings(db)

    token = credentials.credentials

    if cognito_enabled():
        claims = validate_cognito_token(token)
        return synchronize_cognito_user(db, claims)



    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials"
    )



    try:

        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )


        user_id = payload.get("sub")


        if user_id is None:
            raise credentials_exception



    except JWTError:

        raise credentials_exception




    user = get_user_by_id(
        db,
        int(user_id)
    )



    if user is None:

        raise credentials_exception



    return user
