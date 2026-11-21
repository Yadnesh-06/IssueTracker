import os
from urllib.parse import urlsplit

from common.database import check_database_health
from common.exceptions import register_exception_handlers
from common.logging import configure_logging
from common.middleware import RequestIDMiddleware
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.auth import router as auth_router
from app.api.internal import router as internal_router
from app.api.users import router as users_router
from app.core.config import get_settings
from app.database import engine

# The local .env supplies JWT_PUBLIC_KEY, while common.auth reads directly
# from the process environment. Bridge the configured value for local runs.
settings = get_settings()
if settings.JWT_PUBLIC_KEY and not os.environ.get("JWT_PUBLIC_KEY"):
    os.environ["JWT_PUBLIC_KEY"] = settings.JWT_PUBLIC_KEY

logger = configure_logging("auth")

app = FastAPI(
    title="Auth Service",
    description="Authentication and authorization microservice for IssueTracker",
    version="0.1.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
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


@app.middleware("http")
async def validate_auth_cookie_origin(request: Request, call_next):
    """Protect cookie-authenticated endpoints against cross-origin requests."""

    protected_paths = {
        "/api/auth/refresh",
        "/api/auth/logout",
    }

    if request.method == "POST" and request.url.path in protected_paths:
        settings = get_settings()
        allowed_origin = settings.FRONTEND_ORIGIN.rstrip("/")

        origin = request.headers.get("origin")
        referer = request.headers.get("referer")

        def reject_request():
            return JSONResponse(
                status_code=403,
                content={
                    "detail": {
                        "code": "FORBIDDEN_ORIGIN",
                        "message": "Request origin is not allowed",
                    }
                },
            )

        if origin is not None:
            if origin != allowed_origin:
                return reject_request()

        elif referer is not None:
            try:
                parsed = urlsplit(referer)
                referer_origin = f"{parsed.scheme}://{parsed.netloc}"
            except ValueError:
                return reject_request()

            if referer_origin != allowed_origin:
                return reject_request()

        # Requests with neither Origin nor Referer are allowed here
        # for non-browser clients and existing integration tests.

    return await call_next(request)


app.include_router(auth_router)
app.include_router(users_router)
app.include_router(internal_router)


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
