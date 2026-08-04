from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session


from app.database.session import get_db

from app.schemas.user import (
    UserCreate,
    UserLogin,
    RefreshTokenRequest,
    CognitoConfirmation,
    ForgotPasswordRequest,
    ConfirmForgotPasswordRequest,
)

from app.repositories.user_repository import (
    get_user_by_email,
    get_user_by_id,
    create_user
)
from app.config.settings import ACCESS_TOKEN_EXPIRE_MINUTES

from app.services.auth_service import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
)
from app.services.cognito_auth_service import (
    confirm_cognito_user,
    confirm_password_reset,
    login_cognito_user,
    refresh_cognito_session,
    register_cognito_user,
    request_password_reset,
)
from app.services.cognito_service import cognito_enabled
from app.services.system_setting_service import load_aws_storage_settings


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)



@router.post(
    "/register"
)
def register(
    user: UserCreate,
    db: Session = Depends(get_db)
):
    load_aws_storage_settings(db)
    if cognito_enabled():
        return register_cognito_user(user.email, user.password)

    # check email exists

    existing_user = get_user_by_email(
        db,
        user.email
    )


    if existing_user:

        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )


    # hash password

    hashed_password = hash_password(
        user.password
    )


    # create user

    new_user = create_user(
        db,
        email=user.email,
        password=hashed_password,
        role="USER"
    )


    return new_user





@router.post("/login")
def login(
    user: UserLogin,
    db: Session = Depends(get_db)
):
    load_aws_storage_settings(db)
    if cognito_enabled():
        return login_cognito_user(user.email, user.password)


    db_user = get_user_by_email(
        db,
        user.email
    )


    if not db_user:

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )


    if not verify_password(
        user.password,
        db_user.password
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )



    token = create_access_token(
        {
            "sub": str(db_user.id),
            "email": db_user.email,
            "role": db_user.role
        }
    )

    return {
        "access_token": token,
        "refresh_token": create_refresh_token({"sub": str(db_user.id)}),
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "token_type": "bearer",
        "role": db_user.role,
    }


@router.post("/refresh")
def refresh_session(
    data: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    load_aws_storage_settings(db)
    if cognito_enabled():
        return refresh_cognito_session(data.refresh_token)

    payload = decode_refresh_token(data.refresh_token)
    db_user = get_user_by_id(db, int(payload["sub"]))
    if not db_user:
        raise HTTPException(status_code=401, detail="Refresh token user no longer exists")
    token = create_access_token(
        {"sub": str(db_user.id), "email": db_user.email, "role": db_user.role}
    )
    return {
        "access_token": token,
        "refresh_token": data.refresh_token,
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "token_type": "bearer",
        "role": db_user.role,
    }


@router.post("/confirm")
def confirm_signup(data: CognitoConfirmation, db: Session = Depends(get_db)):
    load_aws_storage_settings(db)
    if not cognito_enabled():
        raise HTTPException(status_code=501, detail="Email confirmation is available with Cognito")
    return confirm_cognito_user(data.email, data.code)


@router.post("/forgot-password")
def forgot_password(data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    load_aws_storage_settings(db)
    if not cognito_enabled():
        raise HTTPException(status_code=501, detail="Password reset is available with Cognito")
    return request_password_reset(data.email)


@router.post("/confirm-forgot-password")
def confirm_forgot_password(data: ConfirmForgotPasswordRequest, db: Session = Depends(get_db)):
    load_aws_storage_settings(db)
    if not cognito_enabled():
        raise HTTPException(status_code=501, detail="Password reset is available with Cognito")
    return confirm_password_reset(data.email, data.code, data.new_password)
