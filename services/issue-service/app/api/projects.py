from typing import Annotated

from common.auth import get_current_user
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Project
from app.schemas import ProjectCreate, ProjectResponse

router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
    dependencies=[Depends(get_current_user)],
)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    project_data: ProjectCreate,
    db: Annotated[Session, Depends(get_db)],
):
    project = Project(
        project_key=project_data.project_key,
    )

    db.add(project)

    try:
        db.commit()
        db.refresh(project)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "PROJECT_KEY_ALREADY_EXISTS",
                "message": "A project with this key already exists",
            },
        ) from exc

    return project


@router.get(
    "",
    response_model=list[ProjectResponse],
)
def get_projects(
    db: Annotated[Session, Depends(get_db)],
):
    projects = db.scalars(
        select(Project).order_by(Project.project_key)
    ).all()

    return projects
