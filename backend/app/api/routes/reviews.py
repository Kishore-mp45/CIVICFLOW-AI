"""Staff/Admin HITL review queue, detail, and decision routes (P9-T08)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import Access, DbSession, require_permission
from app.core.permissions import Permission
from app.schemas.reviews import (
    ReviewDecisionRequest,
    ReviewDetailOut,
    ReviewPageOut,
    ReviewSummaryOut,
    ReviewTaskOut,
)
from app.services import review as service

router = APIRouter(prefix="/reviews", tags=["reviews"])

DecideReviews = Annotated[Access, Depends(require_permission(Permission.DECIDE_REVIEW_TASKS))]


@router.get("")
def list_reviews(
    db: DbSession,
    _access: DecideReviews,
    status: Literal["open", "decided", "cancelled", "all"] = "open",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ReviewPageOut:
    """List review tasks ordered with ``possible_hazard`` first, then oldest first."""
    page_result = service.list_review_queue(
        db,
        status_filter=status,
        page=page,
        page_size=page_size,
    )
    enriched = service.enrich_review_queue(db, page_result.items)
    return ReviewPageOut(
        items=[ReviewSummaryOut(**item) for item in enriched],
        total=page_result.total,
        page=page_result.page,
        page_size=page_result.page_size,
    )


@router.get("/{review_id}")
def get_review_detail(
    review_id: int,
    db: DbSession,
    _access: DecideReviews,
) -> ReviewDetailOut:
    """Return full context for a review task: complaint, files, extractions, AI outputs, nearby."""
    detail = service.get_review_detail(db, review_id)
    return ReviewDetailOut(**detail)


@router.post("/{review_id}/decision")
def decide_review(
    review_id: int,
    body: ReviewDecisionRequest,
    db: DbSession,
    access: DecideReviews,
) -> ReviewTaskOut:
    """Submit a staff or admin decision for an open review task."""
    task = service.decide_review_task(
        db,
        review_id=review_id,
        actor=access.user,
        decision=body.decision,
        reason=body.reason,
        edits=body.edits,
        primary_complaint_id=body.primary_complaint_id,
        question=body.question,
        department_id=body.department_id,
        work_order_title=body.work_order_title,
        work_order_summary=body.work_order_summary,
    )
    return ReviewTaskOut(**service.serialize_review_task(task))
