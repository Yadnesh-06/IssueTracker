from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, description="Registered email address or username")
    password: str


class TokenPair(BaseModel):
    """Internal token pair returned by the authentication service."""

    access_token: str
    refresh_token: str


class AccessTokenResponse(BaseModel):
    """Public API response; refresh token is delivered in a cookie."""

    access_token: str
    token_type: str = "bearer"


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    model_config = ConfigDict(extra="forbid")


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)

    model_config = ConfigDict(extra="forbid")


class EmailVerificationStatusResponse(BaseModel):
    email_verified: bool
    verification_status: str


class MessageResponse(BaseModel):
    message: str
