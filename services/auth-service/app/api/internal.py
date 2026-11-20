from secrets import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import get_db
from app.models.user import User, UserStatus

router = APIRouter(prefix="/internal")


def require_service_token(
    token: Annotated[str | None, Header(alias="X-Service-Token")] = None,
) -> None:
    expected = get_settings().INTERNAL_SERVICE_TOKEN
    if (
        not expected
        or not token
        or not compare_digest(token.encode(), expected.encode())
    ):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "FORBIDDEN_SERVICE",
                "message": "A valid service token is required",
            },
        )


@router.get("/users/{id}", dependencies=[Depends(require_service_token)])
def get_user_status(
    id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, UUID | UserStatus]:
    user = db.get(User, id)
    if user is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "USER_NOT_FOUND", "message": "User not found"},
        )
    return {"id": user.id, "status": user.status}
