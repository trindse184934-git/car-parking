from fastapi import HTTPException
from jose import jwt

from app.config.settings import settings


def _client():
    import boto3

    return boto3.client("cognito-idp", region_name=settings.AWS_REGION)


def _require_client_id() -> str:
    if not settings.COGNITO_APP_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Cognito is not configured")
    return settings.COGNITO_APP_CLIENT_ID


def _require_user_pool_id() -> str:
    if not settings.COGNITO_USER_POOL_ID:
        raise HTTPException(status_code=503, detail="Cognito is not configured")
    return settings.COGNITO_USER_POOL_ID


def _safe_call(action):
    try:
        return action()
    except HTTPException:
        raise
    except Exception as exc:
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
        messages = {
            "CodeMismatchException": "Verification code is invalid",
            "ExpiredCodeException": "Verification code has expired",
            "NotAuthorizedException": "Invalid email or password",
            "UserNotConfirmedException": "Email is not confirmed",
            "UsernameExistsException": "Email already registered",
            "InvalidPasswordException": "Password does not meet Cognito policy",
            "LimitExceededException": "Too many requests; try again later",
        }
        raise HTTPException(status_code=400, detail=messages.get(code, "Cognito request failed")) from exc


def register_cognito_user(email: str, password: str) -> dict:
    response = _safe_call(
        lambda: _client().sign_up(
            ClientId=_require_client_id(),
            Username=email,
            Password=password,
            UserAttributes=[{"Name": "email", "Value": email}],
        )
    )
    return {
        "email": email,
        "confirmation_required": not response.get("UserConfirmed", False),
    }


def confirm_cognito_user(email: str, code: str) -> dict:
    _safe_call(
        lambda: _client().confirm_sign_up(
            ClientId=_require_client_id(),
            Username=email,
            ConfirmationCode=code,
        )
    )
    _safe_call(
        lambda: _client().admin_add_user_to_group(
            UserPoolId=_require_user_pool_id(),
            Username=email,
            GroupName="USER",
        )
    )
    return {"confirmed": True}


def login_cognito_user(email: str, password: str) -> dict:
    response = _safe_call(
        lambda: _client().initiate_auth(
            ClientId=_require_client_id(),
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": email, "PASSWORD": password},
        )
    )
    result = response.get("AuthenticationResult", {})
    id_token = result.get("IdToken")
    if not id_token:
        raise HTTPException(status_code=401, detail="Cognito login did not return a token")
    claims = jwt.get_unverified_claims(id_token)
    groups = claims.get("cognito:groups", [])
    return {
        "access_token": id_token,
        "refresh_token": result.get("RefreshToken"),
        "expires_in": result.get("ExpiresIn"),
        "token_type": "bearer",
        "role": "ADMIN" if "ADMIN" in groups else "USER",
    }


def refresh_cognito_session(refresh_token: str) -> dict:
    response = _safe_call(
        lambda: _client().initiate_auth(
            ClientId=_require_client_id(),
            AuthFlow="REFRESH_TOKEN_AUTH",
            AuthParameters={"REFRESH_TOKEN": refresh_token},
        )
    )
    result = response.get("AuthenticationResult", {})
    id_token = result.get("IdToken")
    if not id_token:
        raise HTTPException(status_code=401, detail="Cognito refresh did not return a token")
    claims = jwt.get_unverified_claims(id_token)
    groups = claims.get("cognito:groups", [])
    return {
        "access_token": id_token,
        "refresh_token": refresh_token,
        "expires_in": result.get("ExpiresIn"),
        "token_type": "bearer",
        "role": "ADMIN" if "ADMIN" in groups else "USER",
    }


def request_password_reset(email: str) -> dict:
    _safe_call(
        lambda: _client().forgot_password(
            ClientId=_require_client_id(),
            Username=email,
        )
    )
    return {"code_sent": True}


def confirm_password_reset(email: str, code: str, new_password: str) -> dict:
    _safe_call(
        lambda: _client().confirm_forgot_password(
            ClientId=_require_client_id(),
            Username=email,
            ConfirmationCode=code,
            Password=new_password,
        )
    )
    return {"password_changed": True}
