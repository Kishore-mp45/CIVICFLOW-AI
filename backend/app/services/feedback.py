"""Citizen feedback service (P10-T05, FR-48)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationFailedError,
)
from app.core.permissions import Permission, Scope, scope_for
from app.db.models import Complaint, Feedback, User
from app.services import audit

_COMMENT_MAX_LENGTH = 2000


def submit_feedback(
    session: Session,
    *,
    complaint_id: int,
    citizen: User,
    rating: int,
    comment: str | None = None,
) -> Feedback:
    """Record one 1-5 rating with optional comment on a resolved or closed complaint."""
    if scope_for(citizen.role, Permission.GIVE_FEEDBACK) is Scope.NONE:
        raise PermissionDeniedError()

    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ValidationFailedError(fields={"rating": "Choose a rating from 1 to 5."})

    clean_comment = comment.strip() if comment and comment.strip() else None
    if clean_comment is not None and len(clean_comment) > _COMMENT_MAX_LENGTH:
        raise ValidationFailedError(
            fields={"comment": f"Use no more than {_COMMENT_MAX_LENGTH} characters."}
        )

    complaint = session.scalars(
        select(Complaint).where(Complaint.id == complaint_id).with_for_update()
    ).first()
    if complaint is None:
        raise NotFoundError("That complaint does not exist.")
    if complaint.citizen_id != citizen.id:
        raise PermissionDeniedError()
    if complaint.status not in ("RESOLVED", "CLOSED"):
        raise ConflictError(
            "Feedback can only be submitted once a complaint is resolved or closed.",
            code="invalid_status",
        )

    existing = session.scalars(
        select(Feedback).where(Feedback.complaint_id == complaint.id)
    ).first()
    if existing is not None:
        raise ConflictError(
            "Feedback has already been submitted for this complaint.",
            code="feedback_exists",
        )

    feedback = Feedback(
        complaint_id=complaint.id,
        citizen_id=citizen.id,
        rating=rating,
        comment=clean_comment,
    )
    try:
        with session.begin_nested():
            session.add(feedback)
            session.flush()
    except IntegrityError as error:
        raise ConflictError(
            "Feedback has already been submitted for this complaint.",
            code="feedback_exists",
        ) from error

    audit.record(
        session,
        action="feedback.submit",
        entity_type="feedback",
        entity_id=feedback.id,
        actor=citizen,
        after={
            "complaint_id": complaint.id,
            "rating": rating,
            "has_comment": clean_comment is not None,
        },
    )
    session.commit()
    session.refresh(feedback)
    return feedback


def get_feedback_for_complaint(session: Session, complaint_id: int) -> Feedback | None:
    """Return the citizen feedback for ``complaint_id``, if any."""
    return session.scalars(select(Feedback).where(Feedback.complaint_id == complaint_id)).first()


__all__ = [
    "get_feedback_for_complaint",
    "submit_feedback",
]
