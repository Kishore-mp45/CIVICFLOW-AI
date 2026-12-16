from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import security
from app.db.models import AuditLog, PasswordResetToken, User
from tests.conftest import PASSWORD, csrf, make_department, make_user, sign_in

pytestmark = pytest.mark.integration

USERS = "/api/v1/admin/users"
RESET = "/api/v1/auth/password-reset"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


@pytest.fixture
def admin(client: TestClient, db: Session) -> User:
    user = make_user(db, "admin@example.com", "admin")
    sign_in(client, "admin@example.com")
    return user


def audit_for(db: Session, action: str) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id)))


class TestCreate:
    def test_creates_a_staff_account_with_a_one_time_code(
        self, client: TestClient, admin: User
    ) -> None:
        response = client.post(
            USERS, json={"email": "Staff@Example.com", "role": "staff"}, headers=csrf(client)
        )
        assert response.status_code == 201
        body = response.json()
        assert body["user"]["email"] == "staff@example.com"
        assert body["user"]["role"] == "staff"
        assert body["user"]["is_active"] is True
        assert len(body["reset_code"].replace("-", "")) == 12
        assert "password" not in str(body).lower().replace("reset", "")

    def test_the_new_account_has_no_password_until_the_code_is_used(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        client.post(USERS, json={"email": "s@example.com", "role": "staff"}, headers=csrf(client))
        user = db.scalars(select(User).where(User.email == "s@example.com")).one()
        assert user.password_hash is None

    def test_an_officer_needs_a_department(self, client: TestClient, admin: User) -> None:
        response = client.post(
            USERS, json={"email": "o@example.com", "role": "officer"}, headers=csrf(client)
        )
        assert response.status_code == 422
        assert response.json()["fields"] == {"department_id": "Choose a department."}

    def test_an_officer_is_placed_in_a_department(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        department = make_department(db, "Drainage")
        response = client.post(
            USERS,
            json={"email": "o@example.com", "role": "officer", "department_id": department.id},
            headers=csrf(client),
        )
        assert response.status_code == 201
        assert response.json()["user"]["department_id"] == department.id

    def test_an_inactive_or_missing_department_is_refused(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        inactive = make_department(db, "Closed", active=False)
        for department_id in (inactive.id, 424242):
            response = client.post(
                USERS,
                json={"email": "o@example.com", "role": "officer", "department_id": department_id},
                headers=csrf(client),
            )
            assert response.status_code == 422
            assert "department_id" in response.json()["fields"]

    def test_only_officers_may_have_a_department(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        department = make_department(db)
        response = client.post(
            USERS,
            json={"email": "s@example.com", "role": "staff", "department_id": department.id},
            headers=csrf(client),
        )
        assert response.status_code == 422

    def test_a_taken_email_is_refused(self, client: TestClient, db: Session, admin: User) -> None:
        response = client.post(
            USERS, json={"email": "ADMIN@example.com", "role": "staff"}, headers=csrf(client)
        )
        assert response.status_code == 409
        assert response.json()["code"] == "email_taken"

    def test_an_unknown_role_is_refused(self, client: TestClient, admin: User) -> None:
        response = client.post(
            USERS, json={"email": "x@example.com", "role": "superuser"}, headers=csrf(client)
        )
        assert response.status_code == 422

    def test_creation_and_code_are_audited_but_the_code_is_not_stored(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        body = client.post(
            USERS, json={"email": "s@example.com", "role": "staff"}, headers=csrf(client)
        ).json()
        assert [e.action for e in audit_for(db, "user.create")] == ["user.create"]
        assert audit_for(db, "user.reset_code_issued")
        everything = " ".join(str(e.after) + str(e.before) for e in db.scalars(select(AuditLog)))
        assert body["reset_code"] not in everything


class TestSetUpWithTheCode:
    def create(
        self, client: TestClient, email: str = "new@example.com", role: str = "staff"
    ) -> str:
        return client.post(USERS, json={"email": email, "role": role}, headers=csrf(client)).json()[
            "reset_code"
        ]

    def test_the_new_user_chooses_a_password_and_signs_in(
        self, client: TestClient, admin: User
    ) -> None:
        code = self.create(client)
        client.cookies.clear()
        assert (
            client.post(RESET, json={"code": code, "new_password": "my-own-password"}).status_code
            == 204
        )
        sign_in(client, "new@example.com", "my-own-password")
        assert client.get(ME).json()["role"] == "staff"

    def test_a_code_works_once(self, client: TestClient, admin: User) -> None:
        code = self.create(client)
        client.cookies.clear()
        assert (
            client.post(RESET, json={"code": code, "new_password": "first-password-1"}).status_code
            == 204
        )
        second = client.post(RESET, json={"code": code, "new_password": "second-password-2"})
        assert second.status_code == 400
        assert second.json()["code"] == "invalid_code"
        assert second.json()["message"] == "This code is not valid or has expired."

    @pytest.mark.parametrize("style", [str.lower, lambda c: c.replace("-", ""), lambda c: f" {c} "])
    def test_how_the_code_is_typed_does_not_matter(
        self, client: TestClient, admin: User, style
    ) -> None:
        code = self.create(client)
        client.cookies.clear()
        assert (
            client.post(
                RESET, json={"code": style(code), "new_password": "typed-password-1"}
            ).status_code
            == 204
        )

    def test_a_wrong_code_is_refused(self, client: TestClient) -> None:
        response = client.post(
            RESET, json={"code": "AAAA-BBBB-CCCC", "new_password": "some-password-1"}
        )
        assert response.status_code == 400
        assert response.json()["code"] == "invalid_code"

    def test_an_expired_code_is_refused(self, client: TestClient, db: Session, admin: User) -> None:
        code = self.create(client)
        db.execute(
            update(PasswordResetToken).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        client.cookies.clear()
        assert (
            client.post(RESET, json={"code": code, "new_password": "some-password-1"}).status_code
            == 400
        )

    def test_a_new_code_replaces_the_old_one(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        created = client.post(
            USERS, json={"email": "n@example.com", "role": "staff"}, headers=csrf(client)
        ).json()
        old = created["reset_code"]
        new = client.post(
            f"{USERS}/{created['user']['id']}/reset-code", headers=csrf(client)
        ).json()["code"]
        assert old != new
        client.cookies.clear()
        assert (
            client.post(RESET, json={"code": old, "new_password": "some-password-1"}).status_code
            == 400
        )
        assert (
            client.post(RESET, json={"code": new, "new_password": "some-password-1"}).status_code
            == 204
        )

    def test_a_deactivated_users_code_is_refused(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        code = self.create(client)
        db.execute(update(User).where(User.email == "new@example.com").values(is_active=False))
        client.cookies.clear()
        assert (
            client.post(RESET, json={"code": code, "new_password": "some-password-1"}).status_code
            == 400
        )

    def test_a_weak_password_does_not_use_up_the_code(
        self, client: TestClient, admin: User
    ) -> None:
        code = self.create(client)
        client.cookies.clear()
        assert client.post(RESET, json={"code": code, "new_password": "short"}).status_code == 422
        assert (
            client.post(RESET, json={"code": code, "new_password": "long-enough-1"}).status_code
            == 204
        )

    def test_resetting_ends_the_users_existing_sessions(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        make_user(db, "forgetful@example.com", "citizen")
        other = TestClient(client.app, base_url="http://localhost")
        sign_in(other, "forgetful@example.com")
        assert other.get(ME).status_code == 200
        user_id = db.scalars(select(User.id).where(User.email == "forgetful@example.com")).one()
        code = client.post(f"{USERS}/{user_id}/reset-code", headers=csrf(client)).json()["code"]
        client.cookies.clear()
        assert (
            client.post(RESET, json={"code": code, "new_password": "brand-new-pass-1"}).status_code
            == 204
        )
        assert other.get(ME).status_code == 401  # the old login is gone

    def test_the_old_password_stops_working(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "u@example.com")
        code = client.post(f"{USERS}/{user.id}/reset-code", headers=csrf(client)).json()["code"]
        client.cookies.clear()
        client.post(RESET, json={"code": code, "new_password": "brand-new-pass-1"})
        assert (
            client.post(LOGIN, json={"email": "u@example.com", "password": PASSWORD}).status_code
            == 401
        )

    def test_guessing_codes_is_rate_limited(self, db: Session) -> None:
        from app.core.config import get_settings
        from app.db.session import get_db
        from app.main import create_app
        from tests.conftest import make_settings

        settings = make_settings(rate_limit_attempts_per_ip=3)
        app = create_app(settings)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(app, base_url="http://localhost") as limited:
            codes = [
                limited.post(
                    RESET, json={"code": f"AAAA-BBBB-CC{i:02d}", "new_password": "some-password-1"}
                ).status_code
                for i in range(5)
            ]
        assert codes == [400, 400, 400, 429, 429]

    def test_the_reset_is_audited_without_the_code(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        code = self.create(client)
        client.cookies.clear()
        client.post(RESET, json={"code": code, "new_password": "some-password-1"})
        assert audit_for(db, "user.password_reset")
        assert code not in " ".join(str(e.after) for e in db.scalars(select(AuditLog)))

    def test_codes_are_stored_only_as_hashes(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        code = self.create(client)
        token = db.scalars(select(PasswordResetToken)).one()
        assert token.code_hash == security.hash_reset_code(code)
        assert code.replace("-", "") not in token.code_hash


class TestListAndGet:
    def test_lists_with_paging(self, client: TestClient, db: Session, admin: User) -> None:
        for i in range(5):
            make_user(db, f"citizen{i}@example.com")
        page = client.get(USERS, params={"page_size": 2, "page": 2}).json()
        assert page["total"] == 6 and page["page"] == 2 and page["page_size"] == 2
        assert len(page["items"]) == 2

    def test_filters_by_role_and_status(self, client: TestClient, db: Session, admin: User) -> None:
        make_user(db, "s1@example.com", "staff")
        make_user(db, "s2@example.com", "staff", active=False)
        staff = client.get(USERS, params={"role": "staff"}).json()
        assert {u["email"] for u in staff["items"]} == {"s1@example.com", "s2@example.com"}
        active = client.get(USERS, params={"role": "staff", "is_active": "true"}).json()
        assert [u["email"] for u in active["items"]] == ["s1@example.com"]

    def test_searches_part_of_an_email_and_treats_wildcards_literally(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        make_user(db, "alice@example.com")
        make_user(db, "bob@example.com")
        assert [u["email"] for u in client.get(USERS, params={"q": "ALI"}).json()["items"]] == [
            "alice@example.com"
        ]
        assert client.get(USERS, params={"q": "%"}).json()["total"] == 0
        assert client.get(USERS, params={"q": "_"}).json()["total"] == 0

    def test_never_exposes_password_hashes(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        assert "argon2" not in client.get(USERS).text and "password" not in client.get(USERS).text

    @pytest.mark.parametrize(
        "params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"role": "boss"}]
    )
    def test_bad_query_values_are_refused(
        self, client: TestClient, admin: User, params: dict
    ) -> None:
        assert client.get(USERS, params=params).status_code == 422

    def test_gets_one_user(self, client: TestClient, db: Session, admin: User) -> None:
        user = make_user(db, "one@example.com")
        assert client.get(f"{USERS}/{user.id}").json()["email"] == "one@example.com"

    def test_an_unknown_user_is_a_404(self, client: TestClient, admin: User) -> None:
        response = client.get(f"{USERS}/987654")
        assert response.status_code == 404 and response.json()["code"] == "not_found"


class TestUpdate:
    def patch(self, client: TestClient, user_id: int, **changes: object):
        return client.patch(f"{USERS}/{user_id}", json=changes, headers=csrf(client))

    def test_changes_a_role_and_the_old_login_stops_at_once(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "promote@example.com", "staff")
        other = TestClient(client.app, base_url="http://localhost")
        sign_in(other, "promote@example.com")
        assert other.get(ME).status_code == 200
        assert self.patch(client, user.id, role="citizen").status_code == 200
        assert other.get(ME).status_code == 401  # no waiting for the token to expire

    def test_deactivation_ends_sessions_and_blocks_sign_in(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "leaver@example.com", "staff")
        other = TestClient(client.app, base_url="http://localhost")
        sign_in(other, "leaver@example.com")
        assert self.patch(client, user.id, is_active=False).json()["is_active"] is False
        assert other.get(ME).status_code == 401
        assert (
            other.post(
                LOGIN, json={"email": "leaver@example.com", "password": PASSWORD}
            ).status_code
            == 401
        )

    def test_reactivation_does_not_revive_old_sessions(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "back@example.com", "staff")
        other = TestClient(client.app, base_url="http://localhost")
        sign_in(other, "back@example.com")
        self.patch(client, user.id, is_active=False)
        self.patch(client, user.id, is_active=True)
        assert other.get(ME).status_code == 401
        sign_in(other, "back@example.com")  # a fresh sign in works
        assert other.get(ME).status_code == 200

    def test_moving_a_user_to_officer_needs_a_department(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "s@example.com", "staff")
        assert self.patch(client, user.id, role="officer").status_code == 422
        department = make_department(db)
        response = self.patch(client, user.id, role="officer", department_id=department.id)
        assert response.status_code == 200 and response.json()["department_id"] == department.id

    def test_leaving_the_officer_role_clears_the_department(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        officer = make_user(db, "o@example.com", "officer")
        response = self.patch(client, officer.id, role="staff")
        assert response.status_code == 200 and response.json()["department_id"] is None

    def test_an_officer_can_move_departments(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        officer = make_user(db, "o@example.com", "officer")
        target = make_department(db, "Elsewhere")
        assert (
            self.patch(client, officer.id, department_id=target.id).json()["department_id"]
            == target.id
        )

    def test_a_change_is_audited_with_before_and_after(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "a@example.com", "staff")
        self.patch(client, user.id, role="citizen")
        entry = audit_for(db, "user.update")[0]
        assert entry.before == {"role": "staff", "department_id": None, "is_active": True}
        assert entry.after == {"role": "citizen", "department_id": None, "is_active": True}
        assert entry.actor_id == admin.id and entry.entity_id == str(user.id)

    def test_a_change_that_changes_nothing_leaves_no_trace(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "a@example.com", "staff")
        assert self.patch(client, user.id, role="staff").status_code == 200
        assert audit_for(db, "user.update") == []
        db.refresh(user)
        assert user.token_version == 0

    def test_unknown_fields_are_refused(self, client: TestClient, db: Session, admin: User) -> None:
        user = make_user(db, "a@example.com")
        assert (
            client.patch(
                f"{USERS}/{user.id}", json={"email": "new@example.com"}, headers=csrf(client)
            ).status_code
            == 422
        )
        assert (
            client.patch(
                f"{USERS}/{user.id}", json={"password_hash": "x"}, headers=csrf(client)
            ).status_code
            == 422
        )

    def test_an_unknown_user_is_a_404(self, client: TestClient, admin: User) -> None:
        assert self.patch(client, 987654, role="staff").status_code == 404


class TestLastAdminAndSelf:
    def patch(self, client: TestClient, user_id: int, **changes: object):
        return client.patch(f"{USERS}/{user_id}", json=changes, headers=csrf(client))

    def test_the_last_admin_cannot_be_deactivated(self, client: TestClient, admin: User) -> None:
        response = self.patch(client, admin.id, is_active=False)
        assert response.status_code == 409 and response.json()["code"] == "last_admin"

    def test_an_admin_cannot_remove_their_own_admin_role(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        make_user(db, "second@example.com", "admin")
        response = self.patch(client, admin.id, role="staff")
        assert response.status_code == 409 and response.json()["code"] == "cannot_demote_self"

    def test_the_last_admin_cannot_be_demoted_by_another_route(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        inactive = make_user(db, "idle@example.com", "admin", active=False)
        # `inactive` is not an active Admin, so the only active Admin is still `admin`.
        assert self.patch(client, admin.id, is_active=False).json()["code"] == "last_admin"
        assert inactive.is_active is False

    def test_with_two_admins_one_can_be_deactivated(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        second = make_user(db, "second@example.com", "admin")
        assert self.patch(client, second.id, is_active=False).status_code == 200

    def test_with_two_admins_one_can_be_demoted_by_the_other(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        second = make_user(db, "second@example.com", "admin")
        assert self.patch(client, second.id, role="staff").status_code == 200

    def test_after_demotion_only_one_admin_remains_protected(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        second = make_user(db, "second@example.com", "admin")
        self.patch(client, second.id, role="staff")
        assert self.patch(client, admin.id, is_active=False).json()["code"] == "last_admin"


class TestResetCodeEndpoint:
    def test_issues_a_code_for_an_active_user(
        self, client: TestClient, db: Session, admin: User
    ) -> None:
        user = make_user(db, "u@example.com")
        response = client.post(f"{USERS}/{user.id}/reset-code", headers=csrf(client))
        assert response.status_code == 201
        assert set(response.json()) == {"code", "expires_at"}
        assert audit_for(db, "user.reset_code_issued")

    def test_refuses_a_deactivated_user(self, client: TestClient, db: Session, admin: User) -> None:
        user = make_user(db, "u@example.com", active=False)
        response = client.post(f"{USERS}/{user.id}/reset-code", headers=csrf(client))
        assert response.status_code == 409 and response.json()["code"] == "user_inactive"

    def test_an_unknown_user_is_a_404(self, client: TestClient, admin: User) -> None:
        assert client.post(f"{USERS}/987654/reset-code", headers=csrf(client)).status_code == 404
