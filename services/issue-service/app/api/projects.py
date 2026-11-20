from typing import Annotated

from common.auth import CurrentUser, get_current_user
from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg.errors import UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Project
from app.schemas import ProjectCreate, ProjectResponse

router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    project_data: ProjectCreate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    project = Project(
        key=project_data.key,
        name=project_data.name,
        created_by=current_user.id,
        issue_counter=0,
    )

    db.add(project)

    try:
        db.commit()
        db.refresh(project)
    except IntegrityError as exc:
        db.rollback()

        if (
            isinstance(exc.orig, UniqueViolation)
            and exc.orig.diag.constraint_name == "uq_projects_key"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "PROJECT_KEY_TAKEN",
                    "message": "A project with this key already exists.",
                },
            ) from exc

        raise

    return project


@router.get(
    "",
    response_model=list[ProjectResponse],
)
def get_projects(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    projects = db.scalars(
        select(Project).order_by(Project.key).limit(limit).offset(offset)
    ).all()

    return projects
