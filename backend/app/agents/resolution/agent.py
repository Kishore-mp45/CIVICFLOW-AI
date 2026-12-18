"""Resolution Agent runner (P8-T10): produces a work order draft with checked citations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from sqlalchemy.orm import Session

from app.agents.activity import AgentActivity, counted, describe_passages
from app.agents.base import (
    check_figures,
    evidence_texts,
    mask_pii,
    policy_evidence_note,
    run_agent_with_retry,
)
from app.agents.resolution.prompt import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt
from app.agents.resolution.schema import RecommendedAction, ResolutionAgentOutput
from app.agents.resolution.tools import (
    get_area_name,
    get_category_name,
    get_department_name,
    retrieve_sop_passages,
)
from app.core.config import Settings
from app.llm.client import LLMClientAPI, model_for_agent
from app.workflow.state import (
    WorkflowState,
    effective_category_id,
    effective_department_id,
    effective_location,
    effective_priority_level,
)

_MAX_CITATION_EXCERPT_CHARS = 400


def _string_list(raw: Any) -> list[str]:
    if not isinstance(raw, Sequence) or isinstance(raw, str | bytes):
        return []
    return [str(item).strip() for item in raw if isinstance(item, str) and item.strip()]


def _int_list(raw: Any) -> list[int]:
    if not isinstance(raw, Sequence) or isinstance(raw, str | bytes):
        return []
    return [int(item) for item in raw if isinstance(item, int) and not isinstance(item, bool)]


def _build_citation_record(passage: Mapping[str, Any]) -> dict[str, Any]:
    text = str(passage.get("text") or "").strip()
    if len(text) > _MAX_CITATION_EXCERPT_CHARS:
        excerpt = text[: _MAX_CITATION_EXCERPT_CHARS - 3].rstrip() + "..."
    else:
        excerpt = text
    return {
        "chunk_id": int(passage["chunk_id"]),
        "document_id": int(passage["document_id"]),
        "document_title": passage.get("document_title"),
        "version_id": int(passage["version_id"]),
        "version_label": passage.get("version_label"),
        "section": passage.get("section"),
        "heading_path": passage.get("heading_path"),
        "page_start": passage.get("page_start"),
        "page_end": passage.get("page_end"),
        "excerpt": excerpt,
    }


def _resolve_category_name(
    session: Session,
    *,
    category_id: int | None,
    complaint_section: Mapping[str, Any],
) -> str | None:
    if category_id is None:
        raw_name = complaint_section.get("category_name")
        return str(raw_name).strip() if isinstance(raw_name, str) and raw_name.strip() else None
    db_name = get_category_name(session, category_id)
    if db_name is not None:
        return db_name
    if complaint_section.get("category_id") == category_id:
        raw_name = complaint_section.get("category_name")
        if isinstance(raw_name, str) and raw_name.strip():
            return raw_name.strip()
    return None


def _resolve_department_name(
    session: Session,
    *,
    department_id: int | None,
    department_section: Mapping[str, Any],
) -> str | None:
    if department_id is None:
        return None
    db_name = get_department_name(session, department_id)
    if db_name is not None:
        return db_name
    if department_section.get("department_id") == department_id:
        raw_name = department_section.get("department_name")
        if isinstance(raw_name, str) and raw_name.strip():
            return raw_name.strip()
    return None


def _resolve_area_name(
    session: Session,
    *,
    area_id: int | None,
    verification_section: Mapping[str, Any],
) -> str | None:
    if area_id is None:
        raw_name = verification_section.get("area_name")
        return str(raw_name).strip() if isinstance(raw_name, str) and raw_name.strip() else None
    db_name = get_area_name(session, area_id)
    if db_name is not None:
        return db_name
    if verification_section.get("area_id") == area_id:
        raw_name = verification_section.get("area_name")
        if isinstance(raw_name, str) and raw_name.strip():
            return raw_name.strip()
    return None


def run_resolution_agent(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    activity: AgentActivity | None = None,
) -> dict[str, Any]:
    """Draft a work order with RAG-grounded citations and AI-suggested action labels.

    Never changes complaint status, never creates a ``WorkOrder`` row, and never
    allows unretrieved ``cited_chunk_ids`` (AC-08) or unlabelled actions (BR-07).
    """
    activity = activity or AgentActivity()
    identity = state.get("identity") or {}
    inputs = state.get("inputs") or {}
    complaint_section = state.get("complaint") or {}
    verification_section = state.get("verification") or {}
    department_section = state.get("department") or {}

    raw_control = state.get("control")
    control: dict[str, Any] = (
        deepcopy(dict(raw_control)) if isinstance(raw_control, Mapping) else {}
    )
    control["current_step"] = "resolution"
    errors = list(control.get("errors") or [])

    raw_workflow_run_id = identity.get("workflow_run_id")
    workflow_run_id = (
        int(raw_workflow_run_id)
        if isinstance(raw_workflow_run_id, int) and not isinstance(raw_workflow_run_id, bool)
        else None
    )

    complaint_summary = str(
        complaint_section.get("summary") or inputs.get("description") or ""
    ).strip()
    complaint_details = _string_list(complaint_section.get("details"))
    hazard_indicators = _string_list(complaint_section.get("hazard_indicators"))

    category_id = effective_category_id(state)
    category_name = _resolve_category_name(
        session, category_id=category_id, complaint_section=complaint_section
    )
    priority_level = effective_priority_level(state)
    department_id = effective_department_id(state)
    department_name = _resolve_department_name(
        session, department_id=department_id, department_section=department_section
    )

    loc = effective_location(state)
    address_text = (
        str(loc["address_text"]).strip()
        if isinstance(loc.get("address_text"), str) and loc["address_text"].strip()
        else None
    )
    raw_area_id = loc.get("area_id")
    if raw_area_id is None:
        raw_area_id = verification_section.get("area_id")
    area_id = (
        int(raw_area_id)
        if isinstance(raw_area_id, int) and not isinstance(raw_area_id, bool)
        else None
    )
    area_name = _resolve_area_name(
        session, area_id=area_id, verification_section=verification_section
    )

    evidence_file_ids = _int_list(inputs.get("file_ids"))
    complaint_reference = (
        str(identity["reference"]).strip()
        if isinstance(identity.get("reference"), str) and identity["reference"].strip()
        else None
    )

    query_parts = [
        part
        for part in (
            category_name,
            department_name,
            mask_pii(complaint_summary),
            " ".join(mask_pii(h) for h in hazard_indicators),
        )
        if isinstance(part, str) and part.strip()
    ]
    sop_query = (
        " | ".join(query_parts)
        if query_parts
        else "municipal complaint resolution standard operating procedure"
    )

    passages, retrieved_chunk_ids, retrieval_error = retrieve_sop_passages(
        session,
        query=sop_query,
        settings=settings,
    )
    passages_by_id: dict[int, Mapping[str, Any]] = {
        int(passage["chunk_id"]): passage for passage in passages
    }
    activity.check("Municipal procedures", describe_passages(passages, retrieval_error))

    user_content = build_user_prompt(
        complaint_reference=complaint_reference,
        complaint_summary=complaint_summary,
        complaint_details=complaint_details,
        hazard_indicators=hazard_indicators,
        category_name=category_name,
        category_id=category_id,
        priority_level=priority_level,
        department_name=department_name,
        department_id=department_id,
        address_text=address_text,
        area_name=area_name,
        evidence_file_ids=evidence_file_ids,
        sop_passages=passages,
        retrieval_error=retrieval_error,
    )
    activity.read(
        "From the Complaint Agent", complaint_summary, *complaint_details, *hazard_indicators
    )
    activity.read(
        "Settled in the earlier steps",
        *(
            f"{name}: {value}"
            for name, value in (
                ("Category", category_name),
                ("Priority Level", priority_level),
                ("Assigned Department", department_name),
                ("Confirmed Jurisdiction Area", area_name),
            )
            if value
        ),
    )
    activity.read("Address", address_text)

    def _validate_resolution(output: ResolutionAgentOutput) -> ResolutionAgentOutput:
        unretrieved = [cid for cid in output.cited_chunk_ids if cid not in retrieved_chunk_ids]
        if unretrieved:
            raise ValueError(
                f"Resolution output cited unretrieved chunk IDs {unretrieved}; "
                f"allowed chunk IDs: {sorted(retrieved_chunk_ids)}."
            )

        deduped_citations: list[int] = []
        seen_citations: set[int] = set()
        for cid in output.cited_chunk_ids:
            if cid not in seen_citations:
                seen_citations.add(cid)
                deduped_citations.append(cid)

        if not output.recommended_actions:
            raise ValueError("recommended_actions must contain at least one action (FR-37).")

        check_figures(
            [output.title, output.summary, *(a.action for a in output.recommended_actions)],
            evidence_texts(
                inputs,
                address_text,
                *(passages_by_id[cid].get("text") for cid in deduped_citations),
                *((d.get("edits") or {}).get("summary") for d in state.get("decisions") or []),
            ),
        )

        # Ensure every recommended action remains explicitly labelled as AI-suggested (BR-07).
        normalized_actions = [
            RecommendedAction(action=item.action, is_ai_suggested=True)
            for item in output.recommended_actions
        ]
        return output.model_copy(
            update={
                "cited_chunk_ids": deduped_citations,
                "recommended_actions": normalized_actions,
            }
        )

    validated, error_msg = run_agent_with_retry(
        agent="resolution",
        schema=ResolutionAgentOutput,
        llm_client=llm_client,
        model_name=model_for_agent(settings, "resolution"),
        system_prompt=SYSTEM_PROMPT,
        user_content=user_content,
        prompt_version=PROMPT_VERSION,
        validator=_validate_resolution,
        session=session,
        workflow_run_id=workflow_run_id,
        max_retries=settings.llm_max_retries,
        activity=activity,
    )

    if validated is None:
        errors.append(
            {
                "agent": "resolution",
                "step": "resolution",
                "error": error_msg or "Resolution agent failed.",
            }
        )
        control["errors"] = errors
        return {
            "resolution": None,
            "control": control,
        }

    citations = [_build_citation_record(passages_by_id[cid]) for cid in validated.cited_chunk_ids]
    policy_note = policy_evidence_note(bool(validated.cited_chunk_ids), retrieval_error)
    cited = f", citing {counted(len(citations), 'policy passage')}" if citations else ""
    activity.decide(
        f"Work order: {validated.title}",
        f"{counted(len(validated.recommended_actions), 'suggested action')}{cited}.{policy_note}",
    )
    work_order_draft: dict[str, Any] = {
        "title": validated.title,
        "summary": validated.summary + policy_note,
        "recommended_actions": [
            {
                "action": item.action,
                "is_ai_suggested": True,
                "label": "AI-suggested",
            }
            for item in validated.recommended_actions
        ],
        "recommendations_label": "AI-suggested",
        "cited_chunk_ids": list(validated.cited_chunk_ids),
        "citations": citations,
        "complaint_id": identity.get("complaint_id"),
        "complaint_reference": complaint_reference,
        "category_id": category_id,
        "category_name": category_name,
        "priority_level": priority_level,
        "department_id": department_id,
        "department_name": department_name,
        "location": {
            "latitude": loc.get("latitude"),
            "longitude": loc.get("longitude"),
            "location_source": loc.get("location_source"),
            "location_accuracy_m": loc.get("location_accuracy_m"),
            "address_text": address_text,
            "area_id": area_id,
            "area_name": area_name,
        },
        "evidence_file_ids": evidence_file_ids,
        "target_date": None,
    }

    control["errors"] = errors
    return {
        "resolution": {
            "work_order_draft": work_order_draft,
            "citations": citations,
            "cited_chunk_ids": list(validated.cited_chunk_ids),
            "confidence": validated.confidence,
            "retrieval_error": retrieval_error,
            "prompt_version": PROMPT_VERSION,
        },
        "control": control,
    }
