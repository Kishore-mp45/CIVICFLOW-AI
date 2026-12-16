"""Every cell of the role matrix, checked against a table written out by hand.

The expected table below is copied from PROJECT_REQUIREMENTS.md, Section 7, and is
deliberately separate from the code under test, so a slip in either one is caught.
Y = all records, O = own, D = own department, - = denied.
"""

import pytest

from app.core.permissions import Permission, Role, Scope, scope_for

# permission:            citizen staff officer admin
EXPECTED = {
    "submit_complaint": "Y---",
    "view_complaints": "OYDY",
    "answer_information_requests": "O---",
    "withdraw_complaint": "O---",
    "give_feedback": "O---",
    "view_ai_output": "-YDY",
    "decide_review_tasks": "-Y-Y",
    "change_complaint_fields": "-Y-Y",
    "reject_or_confirm_duplicate": "-Y-Y",
    "close_complaint": "OY-Y",
    "view_work_orders": "-YDY",
    "update_work_orders": "--D-",
    "view_internal_notes": "-YDY",
    "view_dashboard": "-YDY",
    "manage_users": "---Y",
    "manage_reference_data": "---Y",
    "view_audit_trail": "---Y",
}
ROLES = [Role.CITIZEN, Role.STAFF, Role.OFFICER, Role.ADMIN]
SCOPES = {"Y": Scope.ALL, "O": Scope.OWN, "D": Scope.DEPARTMENT, "-": Scope.NONE}


def test_the_expected_table_covers_every_permission() -> None:
    assert set(EXPECTED) == {p.value for p in Permission}


@pytest.mark.parametrize(
    ("permission", "role", "expected"),
    [
        (Permission(name), role, SCOPES[row[index]])
        for name, row in EXPECTED.items()
        for index, role in enumerate(ROLES)
    ],
)
def test_matrix_cell(permission: Permission, role: Role, expected: Scope) -> None:
    assert scope_for(role.value, permission) is expected


@pytest.mark.parametrize("role", ["", "superuser", "ADMIN", "root"])
@pytest.mark.parametrize("permission", list(Permission))
def test_unknown_roles_get_nothing(role: str, permission: Permission) -> None:
    assert scope_for(role, permission) is Scope.NONE


def test_only_officers_may_update_work_orders() -> None:
    allowed = [
        r for r in ROLES if scope_for(r.value, Permission.UPDATE_WORK_ORDERS) is not Scope.NONE
    ]
    assert allowed == [Role.OFFICER]
