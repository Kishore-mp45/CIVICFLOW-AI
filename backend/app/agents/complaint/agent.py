"""Complaint Agent runner and active-category validation (P8-T05)."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from sqlalchemy.orm import Session

from app.agents.activity import AgentActivity
from app.agents.base import check_figures, evidence_texts, run_agent_with_retry
from app.agents.complaint.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from app.agents.complaint.schema import ComplaintAgentOutput
from app.agents.complaint.tools import list_active_categories
from app.core.config import Settings
from app.llm.client import LLMClientAPI, model_for_agent
from app.workflow.state import WorkflowState


def run_complaint_agent(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    activity: AgentActivity | None = None,
) -> dict[str, Any]:
    """Run the Complaint Agent and return only the ``complaint`` and ``control`` updates."""
    activity = activity or AgentActivity()
    identity = state.get("identity") or {}
    raw_run_id = identity.get("workflow_run_id")
    workflow_run_id = int(raw_run_id) if raw_run_id is not None else None

    inputs = state.get("inputs") or {}
    description = str(inputs.get("description") or "")
    raw_suggested = inputs.get("suggested_category_id")
    suggested_category_id = int(raw_suggested) if raw_suggested is not None else None
    raw_parts = inputs.get("parts") or []
    parts = [part for part in raw_parts if isinstance(part, Mapping)]

    updated_control = deepcopy(dict(state.get("control") or {}))
    updated_control["current_step"] = "complaint"

    categories = list_active_categories(session)
    activity.check(
        "Complaint categories",
        f"{len(categories)} in use: {', '.join(name for _, name, _ in categories)}."
        if categories
        else "None are in use.",
    )
    if not categories:
        return _failure_result(
            updated_control, "No active categories available for complaint classification."
        )

    by_id: dict[int, str] = {cat_id: cat_name for cat_id, cat_name, _ in categories}
    by_name_lower: dict[str, tuple[int, str]] = {
        cat_name.strip().lower(): (cat_id, cat_name) for cat_id, cat_name, _ in categories
    }

    def _validate_category(output: ComplaintAgentOutput) -> ComplaintAgentOutput:
        check_figures([output.summary, *output.details], evidence_texts(inputs))
        name_key = output.category_name.strip().lower()
        if output.category_id is not None:
            if output.category_id not in by_id:
                raise ValueError(f"Unknown or inactive category_id {output.category_id!r}.")
            canonical_name = by_id[output.category_id]
            matched_by_name = by_name_lower.get(name_key)
            if matched_by_name is not None and matched_by_name[0] != output.category_id:
                raise ValueError(
                    f"category_id {output.category_id} ({canonical_name!r}) conflicts with "
                    f"category_name {output.category_name!r}."
                )
            return output.model_copy(update={"category_name": canonical_name})

        matched = by_name_lower.get(name_key)
        if matched is None:
            raise ValueError(f"Unknown or inactive category {output.category_name!r}.")
        matched_id, matched_name = matched
        return output.model_copy(update={"category_id": matched_id, "category_name": matched_name})

    user_content = build_user_prompt(
        categories=categories,
        description=description,
        suggested_category_id=suggested_category_id,
        parts=parts,
    )
    activity.read_submission(inputs, user_content)
    if suggested_category_id is not None:
        activity.read(
            "Category the citizen chose",
            by_id.get(suggested_category_id, "One that is no longer in use"),
        )

    validated, error = run_agent_with_retry(
        agent="complaint",
        schema=ComplaintAgentOutput,
        llm_client=llm_client,
        model_name=model_for_agent(settings, "complaint"),
        system_prompt=SYSTEM_PROMPT,
        user_content=user_content,
        prompt_version=PROMPT_VERSION,
        validator=_validate_category,
        session=session,
        workflow_run_id=workflow_run_id,
        max_retries=settings.llm_max_retries,
        activity=activity,
    )

    if validated is None:
        return _failure_result(updated_control, error or "Complaint agent failed.")

    notes = [validated.summary]
    if validated.hazard_indicators:
        notes.append(f"Danger signs: {', '.join(validated.hazard_indicators)}.")
    if validated.possible_multiple_issues:
        notes.append("It may describe more than one problem.")
    activity.decide(validated.category_name, "\n".join(notes))

    return {
        "complaint": validated.model_dump(mode="json"),
        "control": updated_control,
    }


def _failure_result(control: dict[str, Any], message: str) -> dict[str, Any]:
    errors = list(control.get("errors") or [])
    errors.append({"agent": "complaint", "error": message})
    control["errors"] = errors
    return {"complaint": None, "control": control}
