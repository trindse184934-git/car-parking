from app.services.cognito_service import synchronize_cognito_user


def test_cognito_user_sync_creates_and_assigns_admin_role(db):
    user = synchronize_cognito_user(
        db,
        {
            "sub": "cognito-user-1",
            "email": "admin@example.com",
            "cognito:groups": ["ADMIN"],
        },
    )

    assert user.cognito_sub == "cognito-user-1"
    assert user.role == "ADMIN"
    assert user.password == "COGNITO_MANAGED"


def test_cognito_user_sync_reuses_existing_email_account(db):
    first = synchronize_cognito_user(
        db,
        {"sub": "cognito-user-1", "email": "user@example.com"},
    )
    second = synchronize_cognito_user(
        db,
        {"sub": "cognito-user-1", "email": "updated@example.com"},
    )

    assert second.id == first.id
    assert second.email == "user@example.com"
