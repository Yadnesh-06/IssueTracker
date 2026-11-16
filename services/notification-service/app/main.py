import os

from fastapi import FastAPI

from fastapi import HTTPException
from common.database import create_db_engine, check_database_health

from common.logging import configure_logging
from common.middleware import RequestIDMiddleware
from common.exceptions import register_exception_handlers


logger = configure_logging("notification")

app = FastAPI(
    title="Notification Service",
    description="Notification management microservice for IssueTracker",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

database_url = os.getenv("DATABASE_URL")

engine = create_db_engine(database_url) if database_url else None

register_exception_handlers(app, service_name="notification")

app.add_middleware(
    RequestIDMiddleware,
    service_name="notification",
)

@app.get("/health", tags=["Health"])
def health_check():
    if engine is None or not check_database_health(engine):
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Database is unavailable",
            },
        )

    return {
        "status": "ok",
        "db": "ok",
    }
