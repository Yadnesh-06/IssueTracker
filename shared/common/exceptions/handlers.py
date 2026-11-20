
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from common.exceptions.errors import AppError


def register_exception_handlers(
    app: FastAPI,
    service_name: str,
) -> None:
    logger = logging.getLogger(service_name)

    @app.exception_handler(AppError)
    async def app_error_handler(
        request: Request,
        exc: AppError,
    ):
        content = {
            "code": exc.code,
            "message": exc.message,
        }

        if exc.details is not None:
            content["details"] = exc.details

        return JSONResponse(
            status_code=exc.status,
            content=content,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ):
        details = []

        for error in exc.errors():
            details.append({
                "field": ".".join(
                    str(part) for part in error["loc"]
                ),
                "message": error["msg"],
                "type": error["type"],
            })

        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "details": {"errors": details},
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(
        request: Request,
        exc: HTTPException,
    ):
        if isinstance(exc.detail, dict):
            code = exc.detail.get("code", "HTTP_ERROR")
            message = exc.detail.get(
                "message",
                "HTTP request failed",
            )
        else:
            code = "HTTP_ERROR"
            message = str(exc.detail)

        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": code,
                "message": message,
            },
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(
        request: Request,
        exc: Exception,
    ):
        logger.exception("unhandled.exception")

        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
            },
        )
