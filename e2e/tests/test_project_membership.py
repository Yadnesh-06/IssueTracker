"""Membership smoke test for a disposable stack with two active Auth accounts."""

import os
from uuid import uuid4

import httpx
import pytest


@pytest.fixture
def stack():
    base_url = os.getenv("MEMBERSHIP_E2E_URL")
    accounts = [
        os.getenv(f"MEMBERSHIP_E2E_{name}")
        for name in (
            "ADMIN_EMAIL",
            "ADMIN_PASSWORD",
            "MEMBER_EMAIL",
            "MEMBER_PASSWORD",
        )
    ]
    if not base_url or not all(accounts):
        pytest.skip(
            "Configure a disposable MEMBERSHIP_E2E_URL and two active test accounts."
        )
    return base_url, accounts


def test_membership_across_services(stack):
    base_url, accounts = stack
    urls = {
        name: os.getenv(f"MEMBERSHIP_E2E_{name.upper()}_URL", base_url)
        for name in ("auth", "issue", "activity", "notification")
    }

    with httpx.Client(timeout=10) as client:

        def request(service, method, path, expected, *, token=None, **kwargs):
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            response = client.request(
                method, f"{urls[service]}{path}", headers=headers, **kwargs
            )
            assert response.status_code == expected, (
                service,
                method,
                path,
                response.status_code,
            )
            return response

        admin, member = [
            request(
                "auth",
                "POST",
                "/api/auth/login",
                200,
                json={"email": email, "password": password},
            ).json()["access_token"]
            for email, password in (accounts[:2], accounts[2:])
        ]
        member_profile = request(
            "auth", "GET", "/api/users/me", 200, token=member
        ).json()
        member_id = member_profile["id"]
        results = request(
            "auth",
            "GET",
            "/api/users/search",
            200,
            token=admin,
            params={"q": member_profile["username"].upper()},
        ).json()["users"]
        assert member_id in {user["id"] for user in results}

        key = "".join(chr(ord("A") + int(char, 16)) for char in uuid4().hex[:10])
        project = request(
            "issue",
            "POST",
            "/api/projects",
            201,
            token=admin,
            json={"key": key, "name": "Membership smoke test"},
        ).json()
        project_id = project["id"]
        members = f"/api/projects/{project_id}/members"
        assert (
            request("issue", "GET", members, 200, token=admin).json()[0]["role"]
            == "admin"
        )

        issue = request(
            "issue",
            "POST",
            "/api/issues",
            201,
            token=admin,
            json={
                "title": "Private issue",
                "description": "Private details",
                "priority": "low",
                "type": "task",
                "project_id": project_id,
            },
        ).json()
        issue_path = f"/api/issues/{issue['id']}"
        sprint = request(
            "issue",
            "POST",
            "/api/sprints",
            201,
            token=admin,
            json={"project_id": project_id, "name": "Private sprint"},
        ).json()
        sprint_path = f"/api/sprints/{sprint['id']}/start"
        watchers = f"{issue_path}/watchers"

        def assert_private():
            projects = request(
                "issue", "GET", "/api/projects", 200, token=member
            ).json()
            assert project_id not in {row["id"] for row in projects}
            request("issue", "GET", issue_path, 404, token=member)
            request("issue", "POST", sprint_path, 404, token=member)
            for activity_type in ("comments", "worklog"):
                request(
                    "activity",
                    "GET",
                    f"{issue_path}/activity",
                    404,
                    token=member,
                    params={"filter": activity_type},
                )
            request("notification", "GET", watchers, 404, token=member)

        other_key = "".join(chr(ord("A") + int(char, 16)) for char in uuid4().hex[:10])
        request(
            "issue",
            "POST",
            "/api/projects",
            201,
            token=member,
            json={"key": other_key, "name": "Separate private project"},
        )
        assert_private()
        request(
            "issue", "POST", members, 422, token=admin, json={"user_id": str(uuid4())}
        )
        request("issue", "POST", members, 201, token=admin, json={"user_id": member_id})
        request("issue", "POST", members, 409, token=admin, json={"user_id": member_id})
        request(
            "issue", "POST", members, 403, token=member, json={"user_id": str(uuid4())}
        )
        request("issue", "GET", issue_path, 200, token=member)
        request("issue", "POST", sprint_path, 200, token=member)
        request(
            "issue",
            "PATCH",
            issue_path,
            200,
            token=member,
            json={"assignee_id": member_id},
        )
        comment = request(
            "activity",
            "POST",
            f"{issue_path}/comments",
            201,
            token=member,
            json={"body": "Private comment"},
        ).json()
        request(
            "activity",
            "POST",
            f"{issue_path}/worklogs",
            201,
            token=member,
            json={"minutes": 15},
        )
        assert (
            request(
                "activity",
                "GET",
                f"{issue_path}/activity?filter=worklog",
                200,
                token=member,
            ).json()["worklog_total_minutes"]
            == 15
        )
        request("notification", "POST", watchers, 204, token=member)
        assert request("notification", "GET", watchers, 200, token=member).json()[
            "watching"
        ]

        request("issue", "DELETE", f"{members}/{member_id}", 204, token=admin)
        updated_issue = request("issue", "GET", issue_path, 200, token=admin).json()
        assert updated_issue["assignee_id"] is None
        assert_private()
        request(
            "activity", "DELETE", f"/api/comments/{comment['id']}", 404, token=member
        )
        assert (
            request(
                "activity",
                "GET",
                f"{issue_path}/activity?filter=comments",
                200,
                token=admin,
            ).json()["items"][0]["id"]
            == comment["id"]
        )
