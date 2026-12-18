"""Department Agent node implementation (P8-T09)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any

from sqlalchemy.orm import Session

from app.agents.activity import AgentActivity, describe_passages
from app.agents.base import (
    check_figures,
    evidence_texts,
    mask_pii,
    policy_evidence_note,
    run_agent_with_retry,
)
from app.agents.department.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from app.agents.department.schema import DepartmentAgentOutput
from app.agents.department.tools import (
    describe_jurisdiction,
    find_candidate_departments,
    get_category_name,
    retrieve_routing_policies,
)
from app.core.config import Settings
from app.llm.client import LLMClientAPI, model_for_agent
from app.workflow.state import WorkflowState, effective_category_id, effective_location


def _extract_complaint_summary(state: WorkflowState) -> str:
    """Read the complaint summary without accessing raw/processed file evidence."""
    decisions = state.get("decisions") or []
    for entry in reversed(decisions):
        if not isinstance(entry, Mapping):
            continue
        edits = entry.get("edits")
        if isinstance(edits, Mapping):
            raw_summary = edits.get("summary")
            if isinstance(raw_summary, str):
                text = raw_summary.strip()
                if text:
                    return text

    complaint = state.get("complaint")
    if isinstance(complaint, Mapping):
        summary = complaint.get("summary")
        if isinstance(summary, str) and summary.strip():
            return summary.strip()

    inputs = state.get("inputs")
    if isinstance(inputs, Mapping):
        description = inputs.get("description")
        if isinstance(description, str) and description.strip():
            return description.strip()

    return ""


def _build_rag_query(
    *,
    category_name: str | None,
    jurisdiction_summary: str,
    complaint_summary: str,
) -> str:
    parts: list[str] = []
    if category_name:
        parts.append(category_name)
    if jurisdiction_summary and not jurisdiction_summary.startswith("Unknown"):
        parts.append(jurisdiction_summary[:160])
    if complaint_summary:
        parts.append(mask_pii(complaint_summary)[:400])
    return " - ".join(parts)


def _make_output_validator(
    *,
    candidate_ids: set[int],
    retrieved_chunk_ids: set[int],
    forced_department_id: int | None,
    inputs: Any,
    passages: list[dict[str, Any]],
    address: str,
) -> Callable[[DepartmentAgentOutput], DepartmentAgentOutput]:
    def _validate(output: DepartmentAgentOutput) -> DepartmentAgentOutput:
        unretrieved = [
            chunk_id for chunk_id in output.cited_chunk_ids if chunk_id not in retrieved_chunk_ids
        ]
        if unretrieved:
            raise ValueError(
                f"cited_chunk_ids contains unretrieved chunk IDs: {sorted(set(unretrieved))}"
            )
        deduped_citations = list(dict.fromkeys(output.cited_chunk_ids))
        cited = [p.get("text") for p in passages if p.get("chunk_id") in deduped_citations]
        check_figures([output.reason], evidence_texts(inputs, address, *cited))

        if forced_department_id is not None:
            return output.model_copy(
                update={
                    "department_id": forced_department_id,
                    "cited_chunk_ids": deduped_citations,
                }
            )

        if output.department_id is None or output.department_id not in candidate_ids:
            raise ValueError(
                f"department_id {output.department_id!r} is not in candidate IDs "
                f"{sorted(candidate_ids)}."
            )

        return output.model_copy(update={"cited_chunk_ids": deduped_citations})

    return _validate


def _citation_metadata(
    cited_chunk_ids: list[int],
    passages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_id = {int(p["chunk_id"]): p for p in passages}
    citations: list[dict[str, Any]] = []
    for chunk_id in cited_chunk_ids:
        passage = by_id.get(chunk_id)
        if passage is None:
            continue
        citations.append(
            {
                "chunk_id": chunk_id,
                "document_id": passage.get("document_id"),
                "document_title": passage.get("document_title"),
                "version_id": passage.get("version_id"),
                "version_label": passage.get("version_label"),
                "section": passage.get("section"),
                "heading_path": passage.get("heading_path"),
                "page_start": passage.get("page_start"),
                "page_end": passage.get("page_end"),
            }
        )
    return citations


def run_department_agent(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    activity: AgentActivity | None = None,
) -> dict[str, Any]:
    """Run the Department Agent and return ``{"department": ..., "control": ...}``."""
    activity = activity or AgentActivity()
    updated_control: dict[str, Any] = deepcopy(dict(state.get("control") or {}))
    updated_control["current_step"] = "department"
    review_reasons = list(updated_control.get("review_reasons") or [])
    errors = list(updated_control.get("errors") or [])
    updated_control["review_reasons"] = review_reasons
    updated_control["errors"] = errors

    identity = state.get("identity") or {}
    raw_run_id = identity.get("workflow_run_id")
    workflow_run_id = int(raw_run_id) if raw_run_id is not None else None

    category_id = effective_category_id(state)
    location = effective_location(state)
    verification = state.get("verification")
    verification_map = verification if isinstance(verification, Mapping) else None

    raw_area_id = location.get("area_id")
    if raw_area_id is None and verification_map is not None:
        raw_area_id = verification_map.get("area_id")
    area_id = int(raw_area_id) if raw_area_id is not None else None

    candidates = find_candidate_departments(
        session,
        category_id=category_id,
        area_id=area_id,
    )
    candidate_dicts = [{"id": dept_id, "name": dept_name} for dept_id, dept_name in candidates]
    activity.check(
        "Departments responsible for this category and area",
        f"{len(candidates)} found: {', '.join(name for _, name in candidates)}."
        if candidates
        else "None.",
    )

    if not candidates:
        if "no_department_match" not in review_reasons:
            review_reasons.append("no_department_match")
        no_match = (
            "No active department responsibility matches the effective category and jurisdiction."
        )
        activity.decide("No department", no_match)
        return {
            "department": {
                "department_id": None,
                "department_name": None,
                "reason": no_match,
                "cited_chunk_ids": [],
                "citations": [],
                "confidence": 0.0,
                "candidates": [],
                "no_candidate": True,
                "retrieval_error": None,
                "error": None,
            },
            "control": updated_control,
        }

    category_name = get_category_name(session, category_id)
    if category_name is None:
        complaint_section = state.get("complaint")
        if isinstance(complaint_section, Mapping):
            raw_cat_name = complaint_section.get("category_name")
            if isinstance(raw_cat_name, str) and raw_cat_name.strip():
                category_name = raw_cat_name.strip()

    effective_category_label = (
        f"{category_name} (id={category_id})"
        if category_name and category_id is not None
        else (category_name or (f"category_id={category_id}" if category_id is not None else None))
    )

    address_text = location.get("address_text")
    jurisdiction_summary = describe_jurisdiction(
        session,
        area_id=area_id,
        address_text=str(address_text) if isinstance(address_text, str) else None,
        verification=verification_map,
    )
    complaint_summary = _extract_complaint_summary(state)

    rag_query = _build_rag_query(
        category_name=category_name,
        jurisdiction_summary=jurisdiction_summary,
        complaint_summary=complaint_summary,
    )
    passages, retrieved_chunk_ids, retrieval_error = retrieve_routing_policies(
        session,
        query=rag_query,
        settings=settings,
    )
    activity.check("Municipal policies", describe_passages(passages, retrieval_error))

    user_prompt = build_user_prompt(
        candidates=candidates,
        effective_category=effective_category_label,
        jurisdiction_summary=jurisdiction_summary,
        complaint_summary=complaint_summary,
        policy_passages=passages,
        retrieval_note=retrieval_error,
    )
    activity.read("From the Complaint Agent", category_name, complaint_summary)
    activity.read("Area and address", jurisdiction_summary)

    candidate_names = {dept_id: dept_name for dept_id, dept_name in candidates}
    forced_department_id = candidates[0][0] if len(candidates) == 1 else None
    validator = _make_output_validator(
        candidate_ids=set(candidate_names),
        retrieved_chunk_ids=retrieved_chunk_ids,
        forced_department_id=forced_department_id,
        inputs=state.get("inputs"),
        passages=passages,
        address=str(address_text or ""),
    )

    validated, error_message = run_agent_with_retry(
        agent="department",
        schema=DepartmentAgentOutput,
        llm_client=llm_client,
        model_name=model_for_agent(settings, "department"),
        system_prompt=SYSTEM_PROMPT,
        user_content=user_prompt,
        prompt_version=PROMPT_VERSION,
        validator=validator,
        session=session,
        workflow_run_id=workflow_run_id,
        max_retries=settings.llm_max_retries,
        activity=activity,
    )

    if validated is None:
        errors.append(
            {
                "step": "department",
                "error": error_message or "Department agent failed to produce a valid output.",
            }
        )
        return {
            "department": {
                "department_id": None,
                "department_name": None,
                "reason": error_message or "Department agent failed.",
                "cited_chunk_ids": [],
                "citations": [],
                "confidence": 0.0,
                "candidates": candidate_dicts,
                "no_candidate": False,
                "retrieval_error": retrieval_error,
                "error": error_message or "Department agent failed.",
            },
            "control": updated_control,
        }

    selected_id = validated.department_id
    selected_name = candidate_names.get(selected_id) if selected_id is not None else None
    cited_ids = list(validated.cited_chunk_ids)
    reason = validated.reason + policy_evidence_note(bool(cited_ids), retrieval_error)
    activity.decide(selected_name or "No department", reason)

    return {
        "department": {
            "department_id": selected_id,
            "department_name": selected_name,
            "reason": reason,
            "cited_chunk_ids": cited_ids,
            "citations": _citation_metadata(cited_ids, passages),
            "confidence": validated.confidence,
            "candidates": candidate_dicts,
            "no_candidate": False,
            "retrieval_error": retrieval_error,
            "error": None,
        },
        "control": updated_control,
    }
