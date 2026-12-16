"""The command-line scripts, run for real against the test database (inside a rolled-back
transaction). Scripts are easy to forget in testing, and one of them once crashed on its last line."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User
from tests.conftest import PASSWORD, make_user

pytestmark = pytest.mark.integration

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"script_{name}", SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def create_admin(db: Session, monkeypatch: pytest.MonkeyPatch):
    module = load("create_admin")
    # The script opens its own session; give it the test transaction instead of a new connection.
    monkeypatch.setattr(module, "get_engine", lambda: db.get_bind())
    return module


def run(
    module: ModuleType, monkeypatch: pytest.MonkeyPatch, args: list[str], passwords: list[str]
) -> int:
    monkeypatch.setattr(sys, "argv", ["create_admin.py", *args])
    answers = iter(passwords)
    monkeypatch.setattr(module.getpass, "getpass", lambda _prompt: next(answers))
    return module.main()


class TestCreateAdmin:
    def test_creates_the_admin_and_says_so(
        self, create_admin, db: Session, monkeypatch, capsys
    ) -> None:
        assert run(create_admin, monkeypatch, ["boss@example.com"], [PASSWORD, PASSWORD]) == 0
        output = capsys.readouterr().out
        user = db.scalars(select(User).where(User.email == "boss@example.com")).one()
        assert f"Admin created: boss@example.com (id {user.id})" in output
        assert user.role == "admin"

    def test_the_password_is_never_printed(self, create_admin, monkeypatch, capsys) -> None:
        run(create_admin, monkeypatch, ["boss@example.com"], [PASSWORD, PASSWORD])
        captured = capsys.readouterr()
        assert PASSWORD not in captured.out + captured.err

    def test_mismatched_passwords_create_nothing(
        self, create_admin, db: Session, monkeypatch, capsys
    ) -> None:
        assert (
            run(create_admin, monkeypatch, ["boss@example.com"], [PASSWORD, "something-else-1"])
            == 1
        )
        assert "do not match" in capsys.readouterr().err
        assert db.scalars(select(User).where(User.email == "boss@example.com")).first() is None

    def test_refuses_when_an_admin_already_exists(
        self, create_admin, db: Session, monkeypatch, capsys
    ) -> None:
        make_user(db, "existing@example.com", "admin")
        assert run(create_admin, monkeypatch, ["second@example.com"], [PASSWORD, PASSWORD]) == 1
        assert "active Admin already exists" in capsys.readouterr().err

    def test_a_weak_password_is_explained(self, create_admin, monkeypatch, capsys) -> None:
        assert run(create_admin, monkeypatch, ["boss@example.com"], ["short", "short"]) == 1
        assert "characters" in capsys.readouterr().err
