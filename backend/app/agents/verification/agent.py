"""Verification Agent node runner (P8-T06)."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any, cast

from sqlalchemy.orm import Session

from app.agents.base import run_agent_with_retry
from app.agents.verification import tools
from app.agents.verification.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from app.agents.verification.schema import VerificationAgentOutput, VerificationStateOutput
from app.core.config import Settings
from app.llm.client import LLMClientAPI, model_for_agent
from app.support.gis.jurisdiction import JurisdictionStatus
from app.workflow.state import WorkflowState

_VALID_JURISDICTION_STATUSES = frozenset({"found", "outside", "unclear"})


def _normalize_jurisdiction_status(raw_status: Any) -> JurisdictionStatus:
    if isinstance(raw_status, str) and raw_status in _VALID_JURISDICTION_STATUSES:
        return cast(JurisdictionStatus, raw_status)
    return "unclear"


def _make_validator(
    allowed_open_ids: set[int],
) -> Callable[[VerificationAgentOutput], VerificationAgentOutput]:
    def _validate(output: VerificationAgentOutput) -> VerificationAgentOutput:
        invalid_ids = [cid for cid in output.possible_duplicate_ids if cid not in allowed_open_ids]
        if invalid_ids:
            raise ValueError(
                "possible_duplicate_ids must be a subset of nearby open complaint IDs; "
                f"rejected unverified IDs: {invalid_ids}"
            )

        question = output.citizen_question.strip() if output.citizen_question else None
        if not output.is_complete and not question:
            raise ValueError("citizen_question must be non-empty when is_complete is False.")

        deduped_ids = list(dict.fromkeys(output.possible_duplicate_ids))
        missing = [item.strip() for item in output.missing_details if item.strip()]
        contradictions = [item.strip() for item in output.contradictions if item.strip()]
        return output.model_copy(
            update={
                "missing_details": missing,
                "contradictions": contradictions,
                "possible_duplicate_ids": deduped_ids,
                "citizen_question": question,
            }
        )

    return _validate


def run_verification_agent(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
) -> dict[str, Any]:
    """Execute the Verification Agent against PostGIS context and structured LLM output."""
    gis_context = tools.gather_gis_context(session, state)
    nearby_open = list(gis_context.get("nearby_open") or [])
    nearby_closed = list(gis_context.get("nearby_closed") or [])
    allowed_open_ids = {
        int(item["complaint_id"])
        for item in nearby_open
        if isinstance(item, dict) and item.get("complaint_id") is not None
    }

    user_prompt = build_user_prompt(state, gis_context)
    model_name = model_for_agent(settings, "verification")
    identity = state.get("identity") or {}
    raw_run_id = identity.get("workflow_run_id")
    workflow_run_id = int(raw_run_id) if raw_run_id is not None else None

    verified, error = run_agent_with_retry(
        agent="verification",
        schema=VerificationAgentOutput,
        llm_client=llm_client,
        model_name=model_name,
        system_prompt=SYSTEM_PROMPT,
        user_content=user_prompt,
        prompt_version=PROMPT_VERSION,
        validator=_make_validator(allowed_open_ids),
        session=session,
        workflow_run_id=workflow_run_id,
        max_retries=settings.llm_max_retries,
    )

    updated_control = deepcopy(dict(state.get("control") or {}))
    updated_control["current_step"] = "verification"
    errors = list(updated_control.get("errors") or [])

    if verified is None:
        errors.append(
            {
                "agent": "verification",
                "error": error or "Verification agent failed after retries.",
            }
        )
        updated_control["errors"] = errors
        return {"verification": None, "control": updated_control}

    state_output = VerificationStateOutput(
        is_complete=verified.is_complete,
        missing_details=verified.missing_details,
        contradictions=verified.contradictions,
        possible_duplicate_ids=verified.possible_duplicate_ids,
        citizen_question=verified.citizen_question,
        confidence=verified.confidence,
        jurisdiction_status=_normalize_jurisdiction_status(gis_context.get("jurisdiction_status")),
        area_id=gis_context.get("area_id"),
        area_name=gis_context.get("area_name"),
        jurisdiction_message=gis_context.get("jurisdiction_message"),
        nearby_open=nearby_open,
        nearby_closed=nearby_closed,
    )
    updated_control["errors"] = errors
    return {
        "verification": state_output.model_dump(mode="json"),
        "control": updated_control,
    }
