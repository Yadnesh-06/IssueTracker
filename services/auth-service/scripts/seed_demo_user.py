"""Seed a demo account for local development.

Run from services/auth-service with:
    python -m scripts.seed_demo_user
"""

import os

from app.core.config import get_settings
from app.database import SessionLocal
from app.models.user import User
from app.schemas.user import UserRegisterRequest
from app.services.user_service import UserAlreadyExistsError, register_user
from sqlalchemy import func, select


def main() -> None:
    settings = get_settings()

    if settings.APP_ENV.lower() != "development":
        raise SystemExit(
            "Demo-user seeding is allowed only in development."
        )

    username = os.environ.get("DEMO_USERNAME", "demo_user_011")
    email = os.environ.get("DEMO_EMAIL", "demo011@example.com")
    password = os.environ.get("DEMO_PASSWORD")

    if not password:
        raise SystemExit(
            "Set DEMO_PASSWORD before running the seed script."
        )

    data = UserRegisterRequest(
        username=username,
        email=email,
        password=password,
        display_name="Demo User",
    )

    with SessionLocal() as db:
        existing_user = db.scalar(
            select(User).where(
                (func.lower(User.username) == data.username.lower())
                | (func.lower(User.email) == str(data.email).lower())
            )
        )

        if existing_user:
            if (
                existing_user.username.lower() == data.username.lower()
                and existing_user.email.lower() == str(data.email).lower()
            ):
                print(f"Demo user '{username}' already exists. Skipping.")
                return

            raise SystemExit(
                "Demo username or email belongs to a different account."
            )

        try:
            user = register_user(db, data)
        except UserAlreadyExistsError as exc:
            raise SystemExit(
                f"Could not seed demo user: {exc.message}"
            ) from exc

        print(f"Demo user '{user.username}' created successfully.")


if __name__ == "__main__":
    main()
