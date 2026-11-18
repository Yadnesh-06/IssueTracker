from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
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
