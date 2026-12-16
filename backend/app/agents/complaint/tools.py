"""Permitted database read tools for the Complaint Agent (P8-T05)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.reference import Category


def list_active_categories(session: Session) -> list[tuple[int, str, str | None]]:
    """Return active complaint categories as ``(id, name, description)`` tuples."""
    rows = session.execute(
        select(Category.id, Category.name, Category.description)
        .where(Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.name, Category.id)
    ).all()
    return [(int(cat_id), name, description) for cat_id, name, description in rows]
