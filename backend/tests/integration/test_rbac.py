"""AC-11: every role against every permission, through real requests.

A throwaway app gets one route per permission, protected the way real routes will be.
The expected answers are written out separately from the code in app/core/permissions.py.
"""

from typing import Annotated

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import Access, require_permission
from app.core.config import Settings, get_settings
from app.core.permissions import Permission
from app.db.session import get_db
from app.main import create_app
from tests.conftest import csrf, make_user, sign_in

pytestmark = pytest.mark.integration

ROLES = ["citizen", "staff", "officer", "admin"]
# Y = all, O = own, D = own department, - = denied. Order: citizen, staff, officer, admin.
EXPECTED = {
    Permission.SUBMIT_COMPLAINT: "Y---",
    Permission.VIEW_COMPLAINTS: "OYDY",
    Permission.ANSWER_INFORMATION_REQUESTS: "O---",
    Permission.WITHDRAW_COMPLAINT: "O---",
    Permission.GIVE_FEEDBACK: "O---",
    Permission.VIEW_AI_OUTPUT: "-YDY",
    Permission.DECIDE_REVIEW_TASKS: "-Y-Y",
    Permission.CHANGE_COMPLAINT_FIELDS: "-Y-Y",
    Permission.REJECT_OR_CONFIRM_DUPLICATE: "-Y-Y",
    Permission.CLOSE_COMPLAINT: "OY-Y",
    Permission.VIEW_WORK_ORDERS: "-YDY",
    Permission.UPDATE_WORK_ORDERS: "--D-",
    Permission.VIEW_INTERNAL_NOTES: "-YDY",
    Permission.VIEW_DASHBOARD: "-YDY",
    Permission.MANAGE_USERS: "---Y",
    Permission.MANAGE_REFERENCE_DATA: "---Y",
    Permission.VIEW_AUDIT_TRAIL: "---Y",
}
SCOPE_NAMES = {"Y": "all", "O": "own", "D": "department"}


@pytest.fixture
def matrix_client(db: Session, settings: Settings) -> TestClient:
    app: FastAPI = create_app(settings)
    router = APIRouter()
    for permission in Permission:

        def make_route(perm: Permission):
            def route(
                access: Annotated[Access, Depends(require_permission(perm))],
            ) -> dict[str, str]:
                return {"scope": access.scope.value}

            return route

        router.add_api_route(f"/_test/{permission.value}", make_route(permission), methods=["GET"])
        router.add_api_route(f"/_test/{permission.value}", make_route(permission), methods=["POST"])
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app, base_url="http://localhost")


@pytest.mark.parametrize("permission", list(Permission))
@pytest.mark.parametrize("role", ROLES)
def test_every_role_against_every_permission(
    matrix_client: TestClient, db: Session, role: str, permission: Permission
) -> None:
    make_user(db, f"{role}@example.com", role)
    sign_in(matrix_client, f"{role}@example.com")
    cell = EXPECTED[permission][ROLES.index(role)]

    for response in (
        matrix_client.get(f"/_test/{permission.value}"),
        matrix_client.post(f"/_test/{permission.value}", headers=csrf(matrix_client)),
    ):
        if cell == "-":
            assert response.status_code == 403
            assert response.json()["code"] == "forbidden"
        else:
            assert response.status_code == 200
            assert response.json() == {"scope": SCOPE_NAMES[cell]}


@pytest.mark.parametrize("permission", list(Permission))
def test_signed_out_visitors_are_turned_away_everywhere(
    matrix_client: TestClient, permission: Permission
) -> None:
    response = matrix_client.get(f"/_test/{permission.value}")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


def test_a_role_changed_in_the_database_applies_to_the_next_request(
    matrix_client: TestClient, db: Session
) -> None:
    user = make_user(db, "staff@example.com", "staff")
    sign_in(matrix_client, "staff@example.com")
    assert matrix_client.get(f"/_test/{Permission.DECIDE_REVIEW_TASKS.value}").status_code == 200
    user.role = "citizen"
    user.token_version += 1
    db.flush()
    # The old login no longer works at all, so the role cannot be used from an old token.
    assert matrix_client.get(f"/_test/{Permission.DECIDE_REVIEW_TASKS.value}").status_code == 401


def test_denied_requests_are_logged(
    matrix_client: TestClient, db: Session, caplog: pytest.LogCaptureFixture
) -> None:
    make_user(db, "citizen@example.com", "citizen")
    sign_in(matrix_client, "citizen@example.com")
    with caplog.at_level("WARNING", logger="app.access"):
        matrix_client.get(f"/_test/{Permission.MANAGE_USERS.value}")
    record = next(r for r in caplog.records if r.message == "access_denied")
    assert record.permission == "manage_users"  # type: ignore[attr-defined]
    assert record.role == "citizen"  # type: ignore[attr-defined]


@pytest.mark.parametrize("role", ["citizen", "staff", "officer"])
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/admin/users"),
        ("POST", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/users/1"),
        ("PATCH", "/api/v1/admin/users/1"),
        ("POST", "/api/v1/admin/users/1/reset-code"),
    ],
)
def test_only_admins_reach_user_management(
    client: TestClient, db: Session, role: str, method: str, path: str
) -> None:
    make_user(db, f"{role}@example.com", role)
    sign_in(client, f"{role}@example.com")
    response = client.request(method, path, json={}, headers=csrf(client))
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/admin/users"),
        ("POST", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/users/1"),
        ("PATCH", "/api/v1/admin/users/1"),
        ("POST", "/api/v1/admin/users/1/reset-code"),
        ("GET", "/api/v1/auth/me"),
    ],
)
def test_signed_out_requests_to_protected_routes_get_401(
    client: TestClient, method: str, path: str
) -> None:
    assert client.request(method, path, json={}).status_code == 401
