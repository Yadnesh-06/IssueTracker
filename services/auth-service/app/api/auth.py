from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import InvalidRefreshTokenError
from app.database import get_db
from app.schemas.auth_schema import (
    LoginRequest,
    RefreshRequest,
    RefreshResponse,
    TokenResponse,
)
from app.schemas.user import UserRegisterRequest, UserResponse
from app.services.auth_service import (
    InvalidCredentialsError,
    login_user,
    refresh_users_session,
)
from app.services.user_service import (
    UserAlreadyExistsError,
    register_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: UserRegisterRequest,
    db: Annotated[Session, Depends(get_db)],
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
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    data: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    try:
        return login_user(db, data)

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
    "/refresh",
    response_model=RefreshResponse,
    status_code=status.HTTP_200_OK,
)
def refresh(
    data: RefreshRequest,
    db: Annotated[Session, Depends(get_db)],
) -> RefreshResponse:
    """Refresh an authenticated user's session."""

    try:
        tokens = refresh_users_session(
            db=db,
            refresh_token=data.refresh,
        )

        return RefreshResponse(
            access=tokens.access_token,
            refresh=tokens.refresh_token,
        )

    except InvalidRefreshTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_TOKEN",
                "message": "Invalid or expired refresh token",
            },
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
