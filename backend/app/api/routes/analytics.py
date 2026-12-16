"""Dashboard analytics routes (P11-T01, P11-T02)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Access, DbSession, require_permission
from app.core.permissions import Permission
from app.schemas.analytics import DashboardAnalyticsOut
from app.services import analytics as service

router = APIRouter(prefix="/analytics", tags=["analytics"])

ViewDashboard = Annotated[Access, Depends(require_permission(Permission.VIEW_DASHBOARD))]


@router.get("/dashboard", response_model=DashboardAnalyticsOut)
def get_dashboard(
    db: DbSession,
    access: ViewDashboard,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DashboardAnalyticsOut:
    """Return complaint analytics and AI oversight metrics scoped to the caller's role."""
    return service.get_dashboard_analytics(
        db,
        access.context,
        date_from=date_from,
        date_to=date_to,
    )
