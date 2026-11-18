from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import InvalidRefreshTokenError
from app.database import get_db
from app.schemas.auth_schema import AccessTokenResponse, LoginRequest
from app.schemas.user import UserRegisterRequest, UserResponse
from app.services.auth_service import (
    InvalidCredentialsError,
    login_user,
    refresh_users_session,
)
from app.services.refresh_session_service import revoke_refresh_session
from app.services.user_service import (
    UserAlreadyExistsError,
    register_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Store the refresh token in an HTTP-only browser session cookie."""
    settings = get_settings()

    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.APP_ENV.lower() != "development",
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()

    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        secure=settings.APP_ENV.lower() != "development",
        httponly=True,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: UserRegisterRequest, db: Annotated[Session, Depends(get_db)]
) -> UserResponse:
    try:
        user = register_user(db, data)
        return UserResponse.model_validate(user)

    except UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": exc.code,
                "message": exc.message,
            },
        ) from exc


@router.post(
    "/login", response_model=AccessTokenResponse, status_code=status.HTTP_200_OK
)
def login(
    data: LoginRequest, response: Response, db: Annotated[Session, Depends(get_db)]
) -> AccessTokenResponse:
    try:
        tokens = login_user(db, data)

        set_refresh_cookie(response, tokens.refresh_token)

        return AccessTokenResponse(
            access_token=tokens.access_token,
        )

    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Invalid username or password",
            },
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@router.post(
    "/refresh", response_model=AccessTokenResponse, status_code=status.HTTP_200_OK
)
def refresh(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    refresh_token: Annotated[str | None, Cookie(alias="refresh_token")] = None,
) -> AccessTokenResponse | JSONResponse:
    """Renew an authenticated session using the refresh cookie."""

    try:
        if not refresh_token:
            raise InvalidRefreshTokenError()

        tokens = refresh_users_session(
            db=db,
            refresh_token=refresh_token,
        )

        set_refresh_cookie(response, tokens.refresh_token)

        return AccessTokenResponse(
            access_token=tokens.access_token,
        )

    except InvalidRefreshTokenError:
        error_response = JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "detail": {
                    "code": "INVALID_TOKEN",
                    "message": "Invalid or expired refresh token",
                }
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

        clear_refresh_cookie(error_response)

        return error_response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    refresh_token: Annotated[
        str | None,
        Cookie(alias="refresh_token"),
    ] = None,
) -> None:
    """Revoke the refresh session and clear its browser cookie."""

    try:
        if refresh_token:
            revoke_refresh_session(
                db,
                token=refresh_token,
            )
    finally:
        clear_refresh_cookie(response)
