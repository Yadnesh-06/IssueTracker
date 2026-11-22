import os

from common.database import check_database_health, create_db_engine
from common.exceptions import register_exception_handlers
from common.logging import configure_logging
from common.middleware import RequestIDMiddleware
from fastapi import FastAPI, HTTPException

from app.api import activity_router

logger = configure_logging("activity")

app = FastAPI(
    title="Activity Service",
    description="Activity tracking microservice for IssueTracker",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

database_url = os.getenv("DATABASE_URL")

engine = create_db_engine(database_url) if database_url else None

register_exception_handlers(app, service_name="activity")

app.add_middleware(
    RequestIDMiddleware,
    service_name="activity",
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



app.include_router(activity_router)
