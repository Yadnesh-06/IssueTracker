"""Backfill verified creators after applying Issue Service migrations."""

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert

from app.database import SessionLocal
from app.models import Project, ProjectMember
from app.services.auth_client import AuthServiceUnavailableError, get_user_status


def main() -> int:
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL must be configured")

    unresolved = 0
    with SessionLocal() as db:
        projects = db.execute(
            select(Project.id, Project.created_by)
            .where(
                ~exists().where(
                    ProjectMember.project_id == Project.id,
                    ProjectMember.role == "admin",
                )
            )
            .order_by(Project.id)
        ).all()
        for project_id, creator_id in projects:
            reason = "missing creator"
            if creator_id is not None:
                try:
                    status = get_user_status(creator_id)
                except AuthServiceUnavailableError:
                    reason = "Auth Service validation unavailable"
                else:
                    if status == "active":
                        db.execute(
                            insert(ProjectMember)
                            .values(
                                project_id=project_id, user_id=creator_id, role="admin"
                            )
                            .on_conflict_do_update(
                                constraint="uq_project_members_project_user",
                                set_={"role": "admin"},
                            )
                        )
                        db.commit()
                        print(f"{project_id} added verified creator as admin")
                        continue
                    reason = (
                        "creator not found"
                        if status is None
                        else f"creator is {status}"
                    )
            unresolved += 1
            print(f"{project_id} unresolved ({reason})")
    return int(unresolved > 0)


if __name__ == "__main__":
    raise SystemExit(main())
