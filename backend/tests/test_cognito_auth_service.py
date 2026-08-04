from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from jose import jwt

from app.config.settings import settings
from app.services import cognito_auth_service


def test_cognito_login_returns_id_token_and_admin_role(monkeypatch):
    token = jwt.encode(
        {"sub": "cognito-user", "cognito:groups": ["ADMIN"]},
        "test-secret",
        algorithm="HS256",
    )

    class FakeClient:
        def initiate_auth(self, **kwargs):
            assert kwargs["AuthFlow"] == "USER_PASSWORD_AUTH"
            assert kwargs["AuthParameters"]["USERNAME"] == "admin@example.com"
            return {"AuthenticationResult": {"IdToken": token, "RefreshToken": "refresh-token", "ExpiresIn": 3600}}

    monkeypatch.setattr(settings, "COGNITO_APP_CLIENT_ID", "client-id")
    monkeypatch.setattr(cognito_auth_service, "_client", lambda: FakeClient())

    result = cognito_auth_service.login_cognito_user("admin@example.com", "Password123!")

    assert result["access_token"] == token
    assert result["refresh_token"] == "refresh-token"
    assert result["expires_in"] == 3600
    assert result["role"] == "ADMIN"


def test_cognito_refresh_uses_refresh_token_auth(monkeypatch):
    token = jwt.encode(
        {"sub": "cognito-user", "cognito:groups": ["USER"]},
        "test-secret",
        algorithm="HS256",
    )

    class FakeClient:
        def initiate_auth(self, **kwargs):
            assert kwargs == {
                "ClientId": "client-id",
                "AuthFlow": "REFRESH_TOKEN_AUTH",
                "AuthParameters": {"REFRESH_TOKEN": "refresh-token"},
            }
            return {"AuthenticationResult": {"IdToken": token, "ExpiresIn": 3600}}

    monkeypatch.setattr(settings, "COGNITO_APP_CLIENT_ID", "client-id")
    monkeypatch.setattr(cognito_auth_service, "_client", lambda: FakeClient())

    result = cognito_auth_service.refresh_cognito_session("refresh-token")

    assert result["access_token"] == token
    assert result["refresh_token"] == "refresh-token"
    assert result["role"] == "USER"


def test_cognito_register_reports_confirmation_required(monkeypatch):
    class FakeClient:
        def sign_up(self, **kwargs):
            assert kwargs["ClientId"] == "client-id"
            return {"UserConfirmed": False}

    monkeypatch.setattr(settings, "COGNITO_APP_CLIENT_ID", "client-id")
    monkeypatch.setattr(cognito_auth_service, "_client", lambda: FakeClient())

    result = cognito_auth_service.register_cognito_user("driver@example.com", "Password123!")

    assert result == {"email": "driver@example.com", "confirmation_required": True}


def test_cognito_confirmation_adds_user_to_default_group(monkeypatch):
    calls = []

    class FakeClient:
        def confirm_sign_up(self, **kwargs):
            calls.append(("confirm", kwargs))

        def admin_add_user_to_group(self, **kwargs):
            calls.append(("group", kwargs))

    monkeypatch.setattr(settings, "COGNITO_APP_CLIENT_ID", "client-id")
    monkeypatch.setattr(settings, "COGNITO_USER_POOL_ID", "pool-id")
    monkeypatch.setattr(cognito_auth_service, "_client", lambda: FakeClient())

    result = cognito_auth_service.confirm_cognito_user("driver@example.com", "123456")

    assert result == {"confirmed": True}
    assert calls == [
        (
            "confirm",
            {
                "ClientId": "client-id",
                "Username": "driver@example.com",
                "ConfirmationCode": "123456",
            },
        ),
        (
            "group",
            {
                "UserPoolId": "pool-id",
                "Username": "driver@example.com",
                "GroupName": "USER",
            },
        ),
    ]


def test_cognito_known_error_is_safe_for_ui(monkeypatch):
    class CognitoError(Exception):
        response = {"Error": {"Code": "NotAuthorizedException"}}

    class FakeClient:
        def initiate_auth(self, **kwargs):
            raise CognitoError("provider details must not leak")

    monkeypatch.setattr(settings, "COGNITO_APP_CLIENT_ID", "client-id")
    monkeypatch.setattr(cognito_auth_service, "_client", lambda: FakeClient())

    with pytest.raises(HTTPException) as error:
        cognito_auth_service.login_cognito_user("driver@example.com", "wrong")

    assert error.value.status_code == 400
    assert error.value.detail == "Invalid email or password"


def test_cognito_missing_client_id_is_service_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "COGNITO_APP_CLIENT_ID", None)
    monkeypatch.setattr(
        cognito_auth_service,
        "_client",
        lambda: SimpleNamespace(sign_up=lambda **kwargs: {"UserConfirmed": False}),
    )

    with pytest.raises(HTTPException) as error:
        cognito_auth_service.register_cognito_user("driver@example.com", "Password123!")

    assert error.value.status_code == 503
