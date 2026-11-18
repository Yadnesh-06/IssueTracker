
from typing import Annotated
from uuid import uuid4

from common.auth import CurrentUser, get_current_user
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.user import (
    UserBatchRequest,
    UserBatchResponse,
    UserProfileResponse,
    UserProfileUpdateRequest,
    UserSearchResponse,
)
from app.services.image_validation import (
    MAX_PROFILE_PICTURE_SIZE,
    InvalidProfilePictureError,
    validate_profile_picture,
)
from app.services.storage_service import (
    StorageConfigurationError,
    StorageOperationError,
    generate_profile_picture_url,
)
from app.services.user_service import (
    UserNotActiveError,
    UserNotFoundError,
    delete_user_account,
    delete_user_profile_picture,
    get_user_profile,
    get_users_by_ids,
    search_users,
    update_user_profile,
    upload_user_profile_picture,
)

router = APIRouter(prefix="/api/users", tags=["Users"])


def build_profile_response(user) -> UserProfileResponse:
    """Build the profile response with a temporary picture URL."""

    profile = UserProfileResponse.model_validate(user)

    if user.profile_picture_key:
        profile = profile.model_copy(
            update={
                "profile_picture_url": generate_profile_picture_url(
                    user.profile_picture_key
                )
            }
        )

    return profile


@router.get("/me", response_model=UserProfileResponse)
def get_my_profile(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    try:
        user = get_user_profile(db, current_user.id)
        return build_profile_response(user)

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

    except (StorageOperationError, StorageConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "PROFILE_STORAGE_UNAVAILABLE",
                "message": "Profile picture storage is temporarily unavailable",
            },
        ) from exc


@router.patch("/me", response_model=UserProfileResponse)
def update_my_profile(
    data: UserProfileUpdateRequest,
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    try:
        user = update_user_profile(
            db,
            current_user.id,
            data,
            request_id=request.state.request_id,
        )
        return build_profile_response(user)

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

    except (StorageOperationError, StorageConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "PROFILE_STORAGE_UNAVAILABLE",
                "message": "Profile picture storage is temporarily unavailable",
            },
        ) from exc


@router.put("/me/profile-picture", response_model=UserProfileResponse)
async def upload_my_profile_picture(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File()],
) -> UserProfileResponse:
    try:
        # Read one byte beyond the limit to detect oversized files.
        file_content = await file.read(MAX_PROFILE_PICTURE_SIZE + 1)

        content_type = validate_profile_picture(file_content)

        extension = "jpg" if content_type == "image/jpeg" else "png"
        object_key = (
            f"profile-pictures/{current_user.id}/{uuid4().hex}.{extension}"
        )

        user = upload_user_profile_picture(
            db=db,
            user_id=current_user.id,
            object_key=object_key,
            file_content=file_content,
            content_type=content_type,
            request_id=request.state.request_id,
        )

        return build_profile_response(user)

    except InvalidProfilePictureError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_PROFILE_PICTURE",
                "message": str(exc),
            },
        ) from exc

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

    except (StorageOperationError, StorageConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "PROFILE_STORAGE_UNAVAILABLE",
                "message": "Profile picture storage is temporarily unavailable",
            },
        ) from exc

    finally:
        await file.close()


@router.delete("/me/profile-picture", response_model=UserProfileResponse)
def delete_my_profile_picture(
    request: Request,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    try:
        user = delete_user_profile_picture(
            db=db,
            user_id=current_user.id,
            request_id=request.state.request_id,
        )

        return build_profile_response(user)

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

    except (StorageOperationError, StorageConfigurationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "PROFILE_STORAGE_UNAVAILABLE",
                "message": "Profile picture storage is temporarily unavailable",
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


@router.get("/search", response_model=UserSearchResponse)
def search_users_endpoint(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    q: str = Query(
        min_length=2,
        max_length=64,
        description="Username prefix to search for",
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=20,
        description="Maximum number of users to return",
    ),
) -> UserSearchResponse:
    users = search_users(db, q, limit)
    return UserSearchResponse(users=users)


@router.post(
    "/batch",
    response_model=UserBatchResponse,
    response_model_exclude_none=True,
)
def get_users_batch(
    data: UserBatchRequest,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserBatchResponse:
    users = get_users_by_ids(db, data)
    return UserBatchResponse(users=users)
