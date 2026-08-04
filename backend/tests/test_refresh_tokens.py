import pytest
from fastapi import HTTPException

from app.services.auth_service import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
)


def test_local_refresh_token_can_be_decoded():
    token = create_refresh_token({"sub": "42"})

    payload = decode_refresh_token(token)

    assert payload["sub"] == "42"
    assert payload["token_type"] == "refresh"


def test_access_token_cannot_be_used_as_refresh_token():
    token = create_access_token({"sub": "42", "role": "USER"})

    with pytest.raises(HTTPException) as error:
        decode_refresh_token(token)

    assert error.value.status_code == 401
