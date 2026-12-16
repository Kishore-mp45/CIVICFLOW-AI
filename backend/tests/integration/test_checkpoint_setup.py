"""Regression test: checkpoint setup must not run while the caller holds a transaction."""

import pytest
from sqlalchemy.orm import Session

from app.llm.client import FakeLLMClient
from app.workflow import runner
from tests.conftest import make_settings, make_user
from tests.factories import make_complaint

pytestmark = pytest.mark.integration


class _Stop(Exception):
    pass


def test_checkpoint_setup_runs_outside_a_transaction(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    complaint = make_complaint(db, make_user(db, "c@example.com"), status="PROCESSING")
    db.commit()
    seen: list[bool] = []

    def record(_url: str) -> None:
        seen.append(db.in_transaction())
        raise _Stop

    monkeypatch.setattr(runner, "_ensure_checkpoint_schema", record)
    with pytest.raises(_Stop):
        runner.run_complaint_workflow(
            db, complaint_id=complaint.id, settings=make_settings(), llm_client=FakeLLMClient()
        )
    assert seen == [False]
