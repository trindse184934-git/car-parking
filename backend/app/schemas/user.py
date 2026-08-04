from pydantic import BaseModel, ConfigDict



class UserCreate(BaseModel):

    email: str
    password: str



class UserLogin(BaseModel):

    email: str
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class CognitoConfirmation(BaseModel):
    email: str
    code: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ConfirmForgotPasswordRequest(BaseModel):
    email: str
    code: str
    new_password: str



class UserResponse(BaseModel):

    id: int
    email: str
    role: str
    status: str


    model_config = ConfigDict(from_attributes=True)
