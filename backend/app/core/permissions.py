"""The role permission matrix, defined once.

Source: PROJECT_REQUIREMENTS.md, Section 7. The matrix is [Proposed] and awaits formal
approval (PC-19). Anything not listed is denied. This decides what a role may do; the
database queries still have to apply the scope (own records, own department, everything).
"""

from enum import StrEnum


class Role(StrEnum):
    CITIZEN = "citizen"
    STAFF = "staff"
    OFFICER = "officer"
    ADMIN = "admin"


class Scope(StrEnum):
    NONE = "none"
    OWN = "own"
    DEPARTMENT = "department"
    ALL = "all"


class Permission(StrEnum):
    SUBMIT_COMPLAINT = "submit_complaint"
    VIEW_COMPLAINTS = "view_complaints"  # includes the complaint's files
    ANSWER_INFORMATION_REQUESTS = "answer_information_requests"
    WITHDRAW_COMPLAINT = "withdraw_complaint"
    GIVE_FEEDBACK = "give_feedback"  # includes asking to reopen
    VIEW_AI_OUTPUT = "view_ai_output"  # confidence and score details
    DECIDE_REVIEW_TASKS = "decide_review_tasks"
    CHANGE_COMPLAINT_FIELDS = "change_complaint_fields"  # category, priority, department
    REJECT_OR_CONFIRM_DUPLICATE = "reject_or_confirm_duplicate"
    CLOSE_COMPLAINT = "close_complaint"
    VIEW_WORK_ORDERS = "view_work_orders"
    UPDATE_WORK_ORDERS = "update_work_orders"  # start, complete, return
    VIEW_INTERNAL_NOTES = "view_internal_notes"
    VIEW_DASHBOARD = "view_dashboard"
    MANAGE_USERS = "manage_users"
    MANAGE_REFERENCE_DATA = "manage_reference_data"  # also configuration and policy documents
    VIEW_AUDIT_TRAIL = "view_audit_trail"


R, S = Role, Scope

_MATRIX: dict[Permission, dict[Role, Scope]] = {
    Permission.SUBMIT_COMPLAINT: {R.CITIZEN: S.ALL},
    Permission.VIEW_COMPLAINTS: {
        R.CITIZEN: S.OWN,
        R.STAFF: S.ALL,
        R.OFFICER: S.DEPARTMENT,
        R.ADMIN: S.ALL,
    },
    Permission.ANSWER_INFORMATION_REQUESTS: {R.CITIZEN: S.OWN},
    Permission.WITHDRAW_COMPLAINT: {R.CITIZEN: S.OWN},
    Permission.GIVE_FEEDBACK: {R.CITIZEN: S.OWN},
    Permission.VIEW_AI_OUTPUT: {R.STAFF: S.ALL, R.OFFICER: S.DEPARTMENT, R.ADMIN: S.ALL},
    Permission.DECIDE_REVIEW_TASKS: {R.STAFF: S.ALL, R.ADMIN: S.ALL},
    Permission.CHANGE_COMPLAINT_FIELDS: {R.STAFF: S.ALL, R.ADMIN: S.ALL},
    Permission.REJECT_OR_CONFIRM_DUPLICATE: {R.STAFF: S.ALL, R.ADMIN: S.ALL},
    Permission.CLOSE_COMPLAINT: {R.CITIZEN: S.OWN, R.STAFF: S.ALL, R.ADMIN: S.ALL},
    Permission.VIEW_WORK_ORDERS: {R.STAFF: S.ALL, R.OFFICER: S.DEPARTMENT, R.ADMIN: S.ALL},
    Permission.UPDATE_WORK_ORDERS: {R.OFFICER: S.DEPARTMENT},
    Permission.VIEW_INTERNAL_NOTES: {R.STAFF: S.ALL, R.OFFICER: S.DEPARTMENT, R.ADMIN: S.ALL},
    Permission.VIEW_DASHBOARD: {R.STAFF: S.ALL, R.OFFICER: S.DEPARTMENT, R.ADMIN: S.ALL},
    Permission.MANAGE_USERS: {R.ADMIN: S.ALL},
    Permission.MANAGE_REFERENCE_DATA: {R.ADMIN: S.ALL},
    Permission.VIEW_AUDIT_TRAIL: {R.ADMIN: S.ALL},
}


def scope_for(role: str, permission: Permission) -> Scope:
    """What `role` may do with `permission`. Unknown roles and unlisted pairs get nothing."""
    try:
        return _MATRIX[permission].get(Role(role), Scope.NONE)
    except (KeyError, ValueError):
        return Scope.NONE
