import io
import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import JsonFormatter
from app.db.models import AuditLog, User
from tests.conftest import PASSWORD, csrf, make_settings, make_user, sign_in

pytestmark = pytest.mark.integration

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"


def audit_actions(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.action).order_by(AuditLog.id)))


class TestRegister:
    def test_creates_a_citizen(self, client: TestClient, db: Session) -> None:
        response = client.post(REGISTER, json={"email": "New@Example.com", "password": PASSWORD})
        assert response.status_code == 201
        body = response.json()
        assert body["email"] == "new@example.com"
        assert body["role"] == "citizen"
        assert body["department_id"] is None
        assert set(body) == {"id", "email", "role", "department_id"}

    def test_the_password_is_stored_hashed(self, client: TestClient, db: Session) -> None:
        client.post(REGISTER, json={"email": "a@example.com", "password": PASSWORD})
        user = db.scalars(select(User).where(User.email == "a@example.com")).one()
        assert user.password_hash and PASSWORD not in user.password_hash
        assert user.password_hash.startswith("$argon2")

    def test_does_not_sign_the_user_in(self, client: TestClient) -> None:
        client.post(REGISTER, json={"email": "a@example.com", "password": PASSWORD})
        assert client.get(ME).status_code == 401

    def test_cannot_choose_a_role(self, client: TestClient) -> None:
        response = client.post(
            REGISTER, json={"email": "a@example.com", "password": PASSWORD, "role": "admin"}
        )
        assert response.status_code == 422

    def test_a_taken_email_is_reported_next_to_the_field(
        self, client: TestClient, db: Session
    ) -> None:
        make_user(db, "taken@example.com")
        response = client.post(REGISTER, json={"email": "TAKEN@example.com", "password": PASSWORD})
        assert response.status_code == 409
        assert response.json()["code"] == "email_taken"
        assert response.json()["fields"] == {"email": "This email is already registered."}

    def test_the_registration_is_audited_without_personal_data(
        self, client: TestClient, db: Session
    ) -> None:
        client.post(REGISTER, json={"email": "audit@example.com", "password": PASSWORD})
        entry = db.scalars(select(AuditLog).where(AuditLog.action == "user.register")).one()
        assert entry.actor_role == "citizen"
        assert "audit@example.com" not in str(entry.after)

    def test_is_rate_limited(self, db: Session) -> None:
        settings = make_settings(rate_limit_attempts_per_ip=3)
        from app.core.config import get_settings
        from app.db.session import get_db
        from app.main import create_app

        app = create_app(settings)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(app, base_url="http://localhost") as limited:
            codes = [
                limited.post(
                    REGISTER, json={"email": f"u{i}@example.com", "password": PASSWORD}
                ).status_code
                for i in range(5)
            ]
        assert codes == [201, 201, 201, 429, 429]


class TestLogin:
    def test_signs_in_and_sets_two_cookies(self, client: TestClient, db: Session) -> None:
        user = make_user(db, "citizen@example.com")
        response = client.post(LOGIN, json={"email": "Citizen@Example.com", "password": PASSWORD})
        assert response.status_code == 200
        assert response.json() == {
            "id": user.id,
            "email": "citizen@example.com",
            "role": "citizen",
            "department_id": None,
        }
        cookies = response.headers.get_list("set-cookie")
        session_cookie = next(c for c in cookies if c.startswith("civicflow_session="))
        csrf_cookie = next(c for c in cookies if c.startswith("csrf_token="))
        assert "httponly" in session_cookie.lower()
        assert "samesite=lax" in session_cookie.lower()
        assert "httponly" not in csrf_cookie.lower()  # the frontend must read this one
        assert "samesite=lax" in csrf_cookie.lower()

    def test_cookies_are_secure_when_configured(self, db: Session) -> None:
        settings = make_settings(cookie_secure=True)
        from app.core.config import get_settings
        from app.db.session import get_db
        from app.main import create_app

        make_user(db, "s@example.com")
        app = create_app(settings)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(app, base_url="https://localhost") as secure:
            response = secure.post(LOGIN, json={"email": "s@example.com", "password": PASSWORD})
        assert all("secure" in c.lower() for c in response.headers.get_list("set-cookie"))

    def test_the_token_is_not_in_the_response_body(self, client: TestClient, db: Session) -> None:
        make_user(db, "a@example.com")
        response = client.post(LOGIN, json={"email": "a@example.com", "password": PASSWORD})
        assert "token" not in response.text.lower() and "jwt" not in response.text.lower()

    def test_a_wrong_password_and_an_unknown_email_look_identical(
        self, client: TestClient, db: Session
    ) -> None:
        make_user(db, "real@example.com")
        wrong = client.post(
            LOGIN, json={"email": "real@example.com", "password": "not-the-password"}
        )
        unknown = client.post(
            LOGIN, json={"email": "nobody@example.com", "password": "not-the-password"}
        )
        assert wrong.status_code == unknown.status_code == 401
        strip = lambda r: {k: v for k, v in r.json().items() if k != "request_id"}  # noqa: E731
        assert strip(wrong) == strip(unknown)
        assert wrong.json()["code"] == "invalid_credentials"
        assert wrong.json()["message"] == "The email or password is not correct."

    def test_a_deactivated_account_cannot_sign_in(self, client: TestClient, db: Session) -> None:
        make_user(db, "off@example.com", active=False)
        response = client.post(LOGIN, json={"email": "off@example.com", "password": PASSWORD})
        assert response.status_code == 401
        assert response.json()["code"] == "invalid_credentials"

    def test_an_account_without_a_password_cannot_sign_in(
        self, client: TestClient, db: Session
    ) -> None:
        make_user(db, "new@example.com", password=None)
        for attempt in ("", "anything", PASSWORD):
            assert (
                client.post(
                    LOGIN, json={"email": "new@example.com", "password": attempt or "x"}
                ).status_code
                == 401
            )

    def test_success_and_failure_are_audited(self, client: TestClient, db: Session) -> None:
        make_user(db, "a@example.com")
        client.post(LOGIN, json={"email": "a@example.com", "password": "wrong-password"})
        client.post(LOGIN, json={"email": "a@example.com", "password": PASSWORD})
        assert audit_actions(db) == ["auth.login_failed", "auth.login"]

    def test_unknown_emails_leave_no_audit_trace(self, client: TestClient, db: Session) -> None:
        client.post(LOGIN, json={"email": "ghost@example.com", "password": "whatever-1"})
        assert audit_actions(db) == []

    def test_is_rate_limited_per_account(self, db: Session) -> None:
        settings = make_settings(rate_limit_attempts_per_account=3)
        from app.core.config import get_settings
        from app.db.session import get_db
        from app.main import create_app

        make_user(db, "target@example.com")
        app = create_app(settings)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(app, base_url="http://localhost") as limited:
            codes = [
                limited.post(
                    LOGIN, json={"email": "target@example.com", "password": f"wrong-{i}-pw"}
                ).status_code
                for i in range(5)
            ]
            blocked = limited.post(
                LOGIN, json={"email": "target@example.com", "password": PASSWORD}
            )
        assert codes == [401, 401, 401, 429, 429]
        # Even the right password is refused while the limit applies.
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) > 0
        assert "Try again in" in blocked.json()["message"]

    def test_a_blocked_account_does_not_block_other_accounts(self, db: Session) -> None:
        settings = make_settings(rate_limit_attempts_per_account=2)
        from app.core.config import get_settings
        from app.db.session import get_db
        from app.main import create_app

        make_user(db, "a@example.com")
        make_user(db, "b@example.com")
        app = create_app(settings)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(app, base_url="http://localhost") as limited:
            for _ in range(3):
                limited.post(LOGIN, json={"email": "a@example.com", "password": "wrong-password"})
            assert (
                limited.post(
                    LOGIN, json={"email": "b@example.com", "password": PASSWORD}
                ).status_code
                == 200
            )

    def test_the_password_never_appears_in_the_logs(self, client: TestClient, db: Session) -> None:
        make_user(db, "log@example.com")
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(JsonFormatter())
        logging.getLogger().addHandler(handler)
        try:
            client.post(LOGIN, json={"email": "log@example.com", "password": "wrong-secret-pw"})
            client.post(LOGIN, json={"email": "log@example.com", "password": PASSWORD})
        finally:
            logging.getLogger().removeHandler(handler)
        assert "wrong-secret-pw" not in stream.getvalue()
        assert PASSWORD not in stream.getvalue()


class TestCurrentUser:
    def test_returns_the_signed_in_user(self, client: TestClient, db: Session) -> None:
        make_user(db, "me@example.com", "staff")
        sign_in(client, "me@example.com")
        response = client.get(ME)
        assert response.status_code == 200
        assert response.json()["email"] == "me@example.com"
        assert response.json()["role"] == "staff"

    def test_an_officer_has_a_department(self, client: TestClient, db: Session) -> None:
        officer = make_user(db, "o@example.com", "officer")
        sign_in(client, "o@example.com")
        assert client.get(ME).json()["department_id"] == officer.department_id

    def test_requires_sign_in(self, client: TestClient) -> None:
        response = client.get(ME)
        assert response.status_code == 401
        assert response.json()["code"] == "not_authenticated"

    def test_a_tampered_cookie_is_refused(self, client: TestClient, db: Session) -> None:
        make_user(db, "a@example.com")
        sign_in(client, "a@example.com")
        forged = client.cookies["civicflow_session"][:-4] + "xxxx"
        client.cookies.clear()  # replace the real cookie, do not add a second one beside it
        client.cookies.set("civicflow_session", forged)
        assert client.get(ME).status_code == 401

    def test_an_expired_token_is_refused(
        self, client: TestClient, db: Session, settings: Settings
    ) -> None:
        user = make_user(db, "a@example.com")
        past = datetime.now(UTC) - timedelta(hours=3)
        token = jwt.encode(
            {"sub": str(user.id), "ver": 0, "iat": past, "exp": past + timedelta(hours=1)},
            settings.jwt_secret.get_secret_value(),
            algorithm="HS256",
        )
        client.cookies.set("civicflow_session", token)
        assert client.get(ME).status_code == 401

    def test_a_token_for_a_deleted_user_is_refused(
        self, client: TestClient, db: Session, settings: Settings
    ) -> None:
        from app.core.security import create_access_token

        client.cookies.set("civicflow_session", create_access_token(999999, 0, settings))
        assert client.get(ME).status_code == 401

    def test_deactivation_takes_effect_at_once(self, client: TestClient, db: Session) -> None:
        user = make_user(db, "a@example.com")
        sign_in(client, "a@example.com")
        assert client.get(ME).status_code == 200
        user.is_active = False
        db.flush()
        assert client.get(ME).status_code == 401

    def test_a_changed_token_version_ends_the_session(
        self, client: TestClient, db: Session
    ) -> None:
        user = make_user(db, "a@example.com")
        sign_in(client, "a@example.com")
        user.token_version += 1
        db.flush()
        assert client.get(ME).status_code == 401


class TestLogout:
    def test_clears_both_cookies(self, client: TestClient, db: Session) -> None:
        make_user(db, "a@example.com")
        sign_in(client, "a@example.com")
        response = client.post(LOGOUT, headers=csrf(client))
        assert response.status_code == 204
        cleared = response.headers.get_list("set-cookie")
        assert any(c.startswith("civicflow_session=") and "Max-Age=0" in c for c in cleared)
        assert any(c.startswith("csrf_token=") and "Max-Age=0" in c for c in cleared)
        assert client.get(ME).status_code == 401

    def test_works_when_not_signed_in(self, client: TestClient) -> None:
        assert client.post(LOGOUT).status_code == 204


class TestCsrfAndOrigin:
    """Changing data needs the CSRF header. Reading does not."""

    def test_a_signed_in_post_without_the_header_is_refused(
        self, client: TestClient, db: Session
    ) -> None:
        make_user(db, "admin@example.com", "admin")
        sign_in(client, "admin@example.com")
        response = client.post(
            "/api/v1/admin/users", json={"email": "x@example.com", "role": "citizen"}
        )
        assert response.status_code == 403
        assert response.json()["code"] == "csrf_failed"

    def test_a_wrong_header_is_refused(self, client: TestClient, db: Session) -> None:
        make_user(db, "admin@example.com", "admin")
        sign_in(client, "admin@example.com")
        response = client.post(
            "/api/v1/admin/users",
            json={"email": "x@example.com", "role": "citizen"},
            headers={"X-CSRF-Token": "something-else"},
        )
        assert response.json()["code"] == "csrf_failed"

    def test_another_users_token_is_refused(
        self, client: TestClient, db: Session, settings: Settings
    ) -> None:
        from app.core.security import create_csrf_token

        admin = make_user(db, "admin@example.com", "admin")
        sign_in(client, "admin@example.com")
        forged = create_csrf_token(admin.id + 1, settings)
        client.cookies.set("csrf_token", forged)
        response = client.post(
            "/api/v1/admin/users",
            json={"email": "x@example.com", "role": "citizen"},
            headers={"X-CSRF-Token": forged},
        )
        assert response.json()["code"] == "csrf_failed"

    def test_the_right_header_works(self, client: TestClient, db: Session) -> None:
        make_user(db, "admin@example.com", "admin")
        sign_in(client, "admin@example.com")
        response = client.post(
            "/api/v1/admin/users",
            json={"email": "x@example.com", "role": "citizen"},
            headers=csrf(client),
        )
        assert response.status_code == 201

    def test_reads_do_not_need_the_header(self, client: TestClient, db: Session) -> None:
        make_user(db, "admin@example.com", "admin")
        sign_in(client, "admin@example.com")
        assert client.get("/api/v1/admin/users").status_code == 200

    def test_a_request_from_another_website_is_refused(self, client: TestClient) -> None:
        response = client.post(
            LOGIN,
            json={"email": "a@example.com", "password": "x"},
            headers={"Origin": "https://evil.example"},
        )
        assert response.status_code == 403

    def test_a_request_from_the_frontend_is_accepted(self, client: TestClient) -> None:
        response = client.post(
            LOGIN,
            json={"email": "a@example.com", "password": "x"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert response.status_code == 401  # got as far as checking the password

    def test_reads_from_other_origins_are_not_blocked_by_this_check(
        self, client: TestClient
    ) -> None:
        assert (
            client.get("/api/v1/health", headers={"Origin": "https://evil.example"}).status_code
            == 200
        )
