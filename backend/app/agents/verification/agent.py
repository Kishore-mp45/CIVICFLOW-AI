"""Verification Agent node runner (P8-T06)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any, cast

from sqlalchemy.orm import Session

from app.agents.activity import AgentActivity, counted
from app.agents.base import run_agent_with_retry
from app.agents.verification import tools
from app.agents.verification.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from app.agents.verification.schema import VerificationAgentOutput, VerificationStateOutput
from app.core.config import Settings
from app.llm.client import LLMClientAPI, model_for_agent
from app.support.gis.jurisdiction import JurisdictionStatus
from app.workflow.state import WorkflowState, effective_location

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


def _describe_area(gis_context: Mapping[str, Any]) -> str:
    if gis_context.get("jurisdiction_status") == "found":
        return f"Inside {gis_context['area_name']} ({gis_context['area_type']})."
    return str(gis_context.get("jurisdiction_message") or "The area could not be confirmed.")


def _describe_nearby(gis_context: Mapping[str, Any]) -> str:
    """Counts and distances only: the other complaints may belong to another department."""
    if not gis_context.get("nearby_searched", True):
        return "Not searched, because the location is missing or not valid."
    still_open, closed = gis_context["nearby_open"], gis_context["nearby_closed"]
    where = (
        f"within {gis_context['search_distance_m']:g} m "
        f"in the last {gis_context['search_window_days']} days"
    )
    if not still_open and not closed:
        return f"None {where}."
    nearest = min(item["distance_m"] for item in (*still_open, *closed))
    return (
        f"{len(still_open)} open and {len(closed)} closed {where}. "
        f"The nearest is {nearest:.0f} m away."
    )


def _describe_findings(output: VerificationAgentOutput) -> tuple[str, str]:
    """The result and the reason, in the words staff will read."""
    found: list[str] = []
    why: list[str] = []
    if not output.is_complete or output.missing_details:
        found.append("Details are missing")
        why.append(f"Missing: {'; '.join(output.missing_details) or 'not listed'}.")
    if output.contradictions:
        found.append("The evidence does not agree")
        why.append(f"Conflict: {'; '.join(output.contradictions)}.")
    if output.possible_duplicate_ids:
        found.append("It may already be reported")
        same = counted(len(output.possible_duplicate_ids), "open complaint")
        why.append(f"It looks like {same} nearby.")
    if not found:
        return "Ready to act on", "Nothing is missing, conflicting or already reported."
    return ". ".join(found), "\n".join(why)


def run_verification_agent(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    activity: AgentActivity | None = None,
) -> dict[str, Any]:
    """Execute the Verification Agent against PostGIS context and structured LLM output."""
    activity = activity or AgentActivity()
    gis_context = tools.gather_gis_context(session, state)
    activity.check("Municipal area", _describe_area(gis_context))
    activity.check("Similar complaints nearby", _describe_nearby(gis_context))
    nearby_open = list(gis_context.get("nearby_open") or [])
    nearby_closed = list(gis_context.get("nearby_closed") or [])
    allowed_open_ids = {
        int(item["complaint_id"])
        for item in nearby_open
        if isinstance(item, dict) and item.get("complaint_id") is not None
    }

    user_prompt = build_user_prompt(state, gis_context)
    activity.read_submission(state.get("inputs") or {}, user_prompt)
    complaint = state.get("complaint") or {}
    activity.read(
        "From the Complaint Agent", complaint.get("category_name"), complaint.get("summary")
    )
    activity.read("Address", effective_location(state).get("address_text"))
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
        activity=activity,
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

    activity.decide(*_describe_findings(verified))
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
