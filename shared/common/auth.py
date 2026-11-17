
import os
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    username: str


bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={
            "code": "UNAUTHORIZED",
            "message": "Missing, invalid or expired access token",
        },
        headers={"WWW-Authenticate": "Bearer"},
    )


def verify_access_token(token: str) -> CurrentUser:
    public_key = os.getenv("JWT_PUBLIC_KEY")

    if not public_key:
        raise RuntimeError(
            "JWT_PUBLIC_KEY environment variable is not configured"
        )

    public_key = public_key.replace("\\n", "\n")

    try:
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            leeway=30,
            options={
                "require": [
                    "sub",
                    "username",
                    "iat",
                    "exp",
                    "type",
                ]
            },
        )

        if payload["type"] != "access":
            raise unauthorized_error()

        user_id = UUID(payload["sub"])
        username = payload["username"]

        if not isinstance(username, str) or not username.strip():
            raise unauthorized_error()

        return CurrentUser(
            id=user_id,
            username=username,
        )

    except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
        raise unauthorized_error() from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(  # noqa: B008
        bearer_scheme
    ),
) -> CurrentUser:
    if credentials is None:
        raise unauthorized_error()

    return verify_access_token(credentials.credentials)
