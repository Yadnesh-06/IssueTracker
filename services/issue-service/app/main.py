from common.database import check_database_health
from common.exceptions import register_exception_handlers
from common.logging import configure_logging
from common.middleware import RequestIDMiddleware
from fastapi import FastAPI, HTTPException

from app.api.internal_issues import router as internal_issues_router
from app.api.issues import router as issues_router
from app.api.projects import router as projects_router
from app.api.sprints import router as sprints_router
from app.database import engine

logger = configure_logging("issue")

app = FastAPI(
    title="Issue Service",
    description="Issue management microservice for IssueTracker",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

register_exception_handlers(app, service_name="issue")

app.add_middleware(
    RequestIDMiddleware,
    service_name="issue",
)

app.include_router(projects_router, prefix="/api")
app.include_router(issues_router, prefix="/api")
app.include_router(sprints_router, prefix="/api")
app.include_router(internal_issues_router)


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
