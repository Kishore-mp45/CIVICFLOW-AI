"""What agents may touch, what they may run, and what may reach or leave a model."""

import ast
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.agents.base import mask_pii, run_agent_with_retry

AGENTS = Path(__file__).resolve().parents[2] / "app" / "agents"
# Agents read and reason. Changing status, creating work, files and accounts belong elsewhere.
FORBIDDEN_IMPORTS = (
    "app.services.lifecycle",
    "app.services.work_order",
    "app.services.review",
    "app.services.identity",
    "app.services.notification",
    "app.support.files",
    "os",
    "subprocess",
    "shutil",
    "socket",
    "pickle",
    "importlib",
)
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open", "bind_tools"}
POLICY_SEARCH_AGENTS = {"department", "resolution"}


def _imports(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


@pytest.mark.parametrize("path", sorted(AGENTS.rglob("*.py")), ids=lambda p: p.parent.name)
def test_agent_code_stays_inside_its_permissions(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports = _imports(tree)
    for banned in FORBIDDEN_IMPORTS:
        assert not any(n == banned or n.startswith(banned + ".") for n in imports), banned
    called = {
        node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
    }
    # `re.compile` is fine; the built-in `compile` is not.
    builtins = {
        n.func.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    assert not builtins & FORBIDDEN_CALLS
    assert "bind_tools" not in called
    if any(n.startswith("app.support.rag") for n in imports):
        assert path.parent.name in POLICY_SEARCH_AGENTS


@pytest.mark.parametrize(
    "text",
    [
        "my car TN 38 AB 1234 was hit",
        "plate tn38ab1234",
        "bike KA-05-MJ-4521",
        "series 22 BH 1234 AA",
        "aadhaar 2345 6789 0123",
        "PAN ABCDE1234F",
        "call 9876543210 or a.b@example.com",
    ],
)
def test_personal_data_is_masked(text: str) -> None:
    assert "[REDACTED_" in mask_pii(text)


@pytest.mark.parametrize(
    "text",
    [
        "NH 44 near ward 12",
        "as 12 of 2025 reports",
        "work order WO-2026-000001",
        "pipe 2500 3000 litres",
    ],
)
def test_ordinary_text_is_left_alone(text: str) -> None:
    assert mask_pii(text) == text


class _Answer(BaseModel):
    text: str


def test_an_answer_with_a_web_link_is_refused() -> None:
    result, error = run_agent_with_retry(
        agent="resolution",
        schema=_Answer,
        call=lambda: {"text": "See http://bad.example/pay"},
        max_retries=0,
    )
    assert result is None and "web links" in str(error)
