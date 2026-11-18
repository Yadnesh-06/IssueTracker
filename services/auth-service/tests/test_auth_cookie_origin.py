from app.core.config import get_settings


def test_refresh_rejects_untrusted_origin(client):
    response = client.post(
        "/api/auth/refresh",
        headers={
            "Origin": "https://untrusted.example",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN_ORIGIN"


def test_logout_rejects_untrusted_origin(client):
    response = client.post(
        "/api/auth/logout",
        headers={
            "Origin": "https://untrusted.example",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN_ORIGIN"


def test_refresh_allows_trusted_origin(client):
    response = client.post(
        "/api/auth/refresh",
        headers={
            "Origin": get_settings().FRONTEND_ORIGIN,
        },
    )

    # Origin validation succeeds.
    # Authentication fails because no refresh cookie is supplied.
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_TOKEN"


def test_logout_allows_trusted_origin(client):
    response = client.post(
        "/api/auth/logout",
        headers={
            "Origin": get_settings().FRONTEND_ORIGIN,
        },
    )

    assert response.status_code == 204


def test_refresh_rejects_untrusted_referer(client):
    response = client.post(
        "/api/auth/refresh",
        headers={
            "Referer": "https://untrusted.example/page",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN_ORIGIN"
