from pydantic import BaseModel


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh: str


class RefreshResponse(BaseModel):
    access: str
    refresh: str

class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"