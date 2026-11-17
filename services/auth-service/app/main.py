from common.database import check_database_health
from common.exceptions import register_exception_handlers
from common.logging import configure_logging
from common.middleware import RequestIDMiddleware
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.auth import router as auth_router
from app.api.users import router as users_router
from app.database import engine

logger = configure_logging("auth")

app = FastAPI(
    title="Auth Service",
    description="Authentication and authorization microservice for IssueTracker",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

register_exception_handlers(app, service_name="auth")

@app.exception_handler(StarletteHTTPException)
async def auth_http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )

app.add_middleware(
    RequestIDMiddleware,
    service_name="auth",
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "errors": [
                    {
                        "field": ".".join(
                            str(location)
                            for location in error["loc"]
                            if location != "body"
                        ),
                        "message": error["msg"],
                        "type": error["type"],
                    }
                    for error in exc.errors()
                ],
            }
        },
    )


app.include_router(auth_router)
app.include_router(users_router)

@app.get("/health", tags=["Health"])
def health_check():
    if not check_database_health(engine):
        raise HTTPException(
            status_code=503,
            detail={
                "code": "SERVICE_UNAVAILABLE",
                "message": "Database is unavailable",
            },
        )

    return {
    "status": "healthy",
    "db": "ok",
    }
