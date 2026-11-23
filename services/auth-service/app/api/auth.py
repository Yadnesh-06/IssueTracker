import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import InvalidRefreshTokenError
from app.database import get_db
from app.models.user import User
from app.schemas.auth_schema import (
    AccessTokenResponse,
    EmailVerificationStatusResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    ResetPasswordRequest,
)
from app.schemas.user import RegistrationResponse, UserRegisterRequest, UserResponse
from app.services.auth_service import (
    InvalidCredentialsError,
    login_user,
    refresh_users_session,
)
from app.services.email_verification_service import (
    EmailVerificationError,
    request_email_verification,
)
from app.services.email_verification_service import (
    get_email_verification_status as fetch_email_verification_status,
)
from app.services.password_reset_service import (
    InvalidPasswordResetTokenError,
    request_password_reset,
    reset_password,
)
from app.services.refresh_session_service import revoke_refresh_session
from app.services.user_service import (
    UserAlreadyExistsError,
    UserNotActiveError,
    register_user,
)

logger = logging.getLogger(__name__)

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
    response_model=RegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: UserRegisterRequest,
    db: Annotated[Session, Depends(get_db)],
) -> RegistrationResponse:
    try:
        user = register_user(db, data)

    except UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": exc.code,
                "message": exc.message,
            },
        ) from exc

    email_verification_status = "UNAVAILABLE"

    # SES recipient verification is a sandbox email-delivery
    # requirement, not an application authentication requirement.
    if user.email:
        user.email_verification_requested_at = datetime.now(UTC)
        db.commit()
        try:
            requested_status = request_email_verification(user.email)
            if requested_status in {"PENDING", "SUCCESS"}:
                email_verification_status = requested_status

        except EmailVerificationError:
            logger.exception("Could not initiate SES recipient verification")

    user_response = UserResponse.model_validate(user)
    return RegistrationResponse.model_validate(
        {
            **user_response.model_dump(),
            "email_verification_status": email_verification_status,
        }
    )


@router.post(
    "/resend-email-verification",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def resend_email_verification(
    data: ForgotPasswordRequest,
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    """Resend SES verification without revealing whether an account exists."""
    generic_message = (
        "If an unverified account exists for that email, a verification email "
        "has been requested. Check your inbox and spam folder. Wait one minute "
        "before requesting another email."
    )
    normalized_email = str(data.email).lower()
    user = db.scalar(
        select(User)
        .where(User.email == normalized_email)
        .with_for_update()
    )
    now = datetime.now(UTC)

    if user is None or user.email_verified:
        return MessageResponse(message=generic_message)

    last_requested = user.email_verification_requested_at
    if last_requested is not None:
        if last_requested.tzinfo is None:
            last_requested = last_requested.replace(tzinfo=UTC)
        if now - last_requested < timedelta(seconds=60):
            return MessageResponse(message=generic_message)

    # Save the throttle before contacting AWS to prevent concurrent resend calls.
    user.email_verification_requested_at = now
    db.commit()
    try:
        request_email_verification(normalized_email)
    except EmailVerificationError:
        logger.exception("Could not resend SES recipient verification")

    return MessageResponse(message=generic_message)


@router.get(
    "/email-verification-status",
    response_model=EmailVerificationStatusResponse,
    status_code=status.HTTP_200_OK,
)
def sync_email_verification_status(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> EmailVerificationStatusResponse:
    """Retrieve the authenticated user's SES recipient status."""

    user = db.get(User, current_user.id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "message": "User not found",
            },
        )

    if not user.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "EMAIL_NOT_AVAILABLE",
                "message": "The account does not have an email address",
            },
        )

    try:
        verification_status = fetch_email_verification_status(user.email)

    except EmailVerificationError as exc:
        logger.warning(
            "Could not retrieve SES verification status for user %s",
            user.id,
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "EMAIL_VERIFICATION_UNAVAILABLE",
                "message": "Email verification status is temporarily unavailable",
            },
        ) from exc

    return EmailVerificationStatusResponse(
        email_verified=verification_status == "SUCCESS",
        verification_status=verification_status,
    )


@router.post(
    "/login",
    response_model=AccessTokenResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    data: LoginRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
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
    "/refresh",
    response_model=AccessTokenResponse,
    status_code=status.HTTP_200_OK,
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

    except UserNotActiveError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_NOT_ACTIVE",
                "message": "Account is not active",
            },
        ) from exc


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
            revoke_refresh_session(db, token=refresh_token)
    finally:
        clear_refresh_cookie(response)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def forgot_password(
    data: ForgotPasswordRequest,
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    request_password_reset(db, data)

    return MessageResponse(
        message=(
            "If an eligible account exists for that email address, "
            "password reset instructions will be sent."
        )
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
)
def reset_password_endpoint(
    data: ResetPasswordRequest,
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    try:
        reset_password(db, data)

    except InvalidPasswordResetTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_OR_EXPIRED_RESET_TOKEN",
                "message": "The password reset link is invalid or has expired.",
            },
        ) from exc

    return MessageResponse(message="Your password has been reset successfully.")
