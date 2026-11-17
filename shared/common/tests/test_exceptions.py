
import unittest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from common.exceptions import (
    AppError,
    register_exception_handlers,
)


class TestExceptionHandlers(unittest.TestCase):

    def setUp(self):
        app = FastAPI()
        register_exception_handlers(app, "test-service")

        class TestPayload(BaseModel):
            name: str
            count: int

        @app.get("/app-error")
        def raise_app_error():
            raise AppError(
                code="ISSUE_NOT_FOUND",
                message="Issue does not exist",
                status=404,
                details={"issue_id": "123"},
            )

        @app.get("/http-error")
        def raise_http_error():
            raise HTTPException(
                status_code=403,
                detail="Access denied",
            )

        @app.get("/custom-http-error")
        def raise_custom_http_error():
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "UNAUTHORIZED",
                    "message": "Invalid access token",
                },
                headers={"WWW-Authenticate": "Bearer"},
            )

        @app.post("/validate")
        def validate_payload(payload: TestPayload):
            return payload

        @app.get("/unexpected")
        def raise_unexpected_error():
            raise RuntimeError("Sensitive internal details")

        self.client = TestClient(
            app,
            raise_server_exceptions=False,
        )

    def tearDown(self):
        self.client.close()

    def test_app_error(self):
        response = self.client.get("/app-error")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json(),
            {
                "code": "ISSUE_NOT_FOUND",
                "message": "Issue does not exist",
                "details": {"issue_id": "123"},
            },
        )

    def test_http_error(self):
        response = self.client.get("/http-error")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json(),
            {
                "code": "HTTP_ERROR",
                "message": "Access denied",
            },
        )

    def test_custom_http_error(self):
        response = self.client.get("/custom-http-error")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json()["code"],
            "UNAUTHORIZED",
        )
        self.assertEqual(
            response.headers["WWW-Authenticate"],
            "Bearer",
        )

    def test_validation_error(self):
        response = self.client.post(
            "/validate",
            json={"name": "test", "count": "invalid"},
        )

        self.assertEqual(response.status_code, 422)

        body = response.json()
        self.assertEqual(body["code"], "VALIDATION_ERROR")
        self.assertIn("errors", body["details"])

    def test_unexpected_error(self):
        response = self.client.get("/unexpected")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
            },
        )

        self.assertNotIn(
            "Sensitive internal details",
            response.text,
        )


if __name__ == "__main__":
    unittest.main()
