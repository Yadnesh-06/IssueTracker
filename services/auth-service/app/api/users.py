
from typing import Annotated

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.user import UserProfileUpdateRequest, UserResponse
from app.services.user_service import (
    UserNotActiveError,
    UserNotFoundError,
    get_user_profile,
    update_user_profile,
    delete_user_account,
)

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def get_my_profile(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    try:
        user = get_user_profile(db, current_user.id)
        return UserResponse.model_validate(user)

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "message": "User not found",
            },
        ) from exc

    except UserNotActiveError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_NOT_ACTIVE",
                "message": "Account is not active",
            },
        ) from exc


@router.patch("/me", response_model=UserResponse)
def update_my_profile(
    data: UserProfileUpdateRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    try:
        user = update_user_profile(
            db,
            current_user.id,
            data,
            request_id=request.state.request_id,
        )
        return UserResponse.model_validate(user)

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "message": "User not found",
            },
        ) from exc

    except UserNotActiveError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_NOT_ACTIVE",
                "message": "Account is not active",
            },
        ) from exc



@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    try:
        delete_user_account(
            db,
            current_user.id,
            request_id=request.state.request_id,
        )
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "USER_NOT_FOUND",
                "message": "User not found",
            },
        ) from exc

    except UserNotActiveError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ACCOUNT_NOT_ACTIVE",
                "message": "Account is not active",
            },
        ) from exc
