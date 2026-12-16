import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import AuditLog, User
from app.services.bootstrap import create_first_admin
from tests.conftest import PASSWORD, make_user

pytestmark = pytest.mark.integration


def test_creates_an_admin_who_can_use_the_password(db: Session) -> None:
    from app.core import security

    user = create_first_admin(db, email="  Boss@Example.com ", password=PASSWORD)
    assert (user.email, user.role, user.is_active) == ("boss@example.com", "admin", True)
    assert user.department_id is None
    assert user.password_hash and security.verify_password(user.password_hash, PASSWORD)


def test_the_creation_is_audited(db: Session) -> None:
    user = create_first_admin(db, email="boss@example.com", password=PASSWORD)
    entry = db.scalars(select(AuditLog).where(AuditLog.entity_id == str(user.id))).one()
    assert entry.action == "user.create"
    assert "command line" in (entry.reason or "")
    assert PASSWORD not in str(entry.after)


def test_refuses_when_an_admin_already_exists(db: Session) -> None:
    make_user(db, "existing@example.com", "admin")
    with pytest.raises(AppError) as error:
        create_first_admin(db, email="second@example.com", password=PASSWORD)
    assert error.value.code == "admin_exists"
    assert db.scalars(select(User).where(User.email == "second@example.com")).first() is None


def test_an_inactive_admin_does_not_count(db: Session) -> None:
    make_user(db, "gone@example.com", "admin", active=False)
    assert create_first_admin(db, email="new@example.com", password=PASSWORD).role == "admin"


def test_can_add_another_admin_when_asked(db: Session) -> None:
    make_user(db, "existing@example.com", "admin")
    user = create_first_admin(
        db, email="second@example.com", password=PASSWORD, allow_additional=True
    )
    assert user.role == "admin"


def test_refuses_a_taken_email(db: Session) -> None:
    make_user(db, "taken@example.com", "citizen")
    with pytest.raises(AppError) as error:
        create_first_admin(db, email="taken@example.com", password=PASSWORD)
    assert error.value.code == "email_taken"


@pytest.mark.parametrize("password", ["short", "x" * 129, ""])
def test_refuses_a_bad_password(db: Session, password: str) -> None:
    with pytest.raises(AppError):
        create_first_admin(db, email="a@example.com", password=password)


@pytest.mark.parametrize("email", ["", "no-at-sign", "@missing-name.com", "missing-domain@"])
def test_refuses_a_bad_email(db: Session, email: str) -> None:
    with pytest.raises(AppError):
        create_first_admin(db, email=email, password=PASSWORD)
