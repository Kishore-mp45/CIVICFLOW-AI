"""Dashboard analytics service (P11-T01, P11-T02)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy.orm import Session

from app.repositories import analytics as repo
from app.repositories.scope import ScopeContext
from app.schemas.analytics import (
    AgentOverrideCountOut,
    AiOversightOut,
    CategoryCountOut,
    DailyCountOut,
    DashboardAnalyticsOut,
    DepartmentCountOut,
    PriorityCountOut,
    StatusCountOut,
)


def get_dashboard_analytics(
    session: Session,
    context: ScopeContext,
    *,
    date_from: date | datetime | None = None,
    date_to: date | datetime | None = None,
) -> DashboardAnalyticsOut:
    """Compute scoped dashboard KPIs, breakdowns, timings, and AI oversight metrics."""
    bounds = repo.normalize_date_bounds(date_from, date_to)
    complaints = repo.fetch_complaint_aggregates(session, context, bounds)
    oversight = repo.fetch_ai_oversight(session, context, bounds)

    total_runs = oversight.total_runs
    review_rate = round(oversight.reviewed_runs / total_runs, 4) if total_runs > 0 else 0.0
    with_runs = oversight.complaints_with_runs

    def share(count: int) -> float:
        return round(count / with_runs, 4) if with_runs else 0.0

    return DashboardAnalyticsOut(
        total_complaints=complaints.total_complaints,
        open_backlog=complaints.open_backlog,
        by_status=[
            StatusCountOut(status=status, count=count) for status, count in complaints.by_status
        ],
        by_category=[
            CategoryCountOut(category_id=cat_id, category_name=name, count=count)
            for cat_id, name, count in complaints.by_category
        ],
        by_priority=[
            PriorityCountOut(priority_level=level, count=count)
            for level, count in complaints.by_priority
        ],
        by_department=[
            DepartmentCountOut(department_id=dept_id, department_name=name, count=count)
            for dept_id, name, count in complaints.by_department
        ],
        daily_counts=[
            DailyCountOut(date=day, count=count) for day, count in complaints.daily_counts
        ],
        median_assignment_hours=complaints.median_assignment_hours,
        median_resolution_hours=complaints.median_resolution_hours,
        ai_oversight=AiOversightOut(
            total_runs=total_runs,
            review_rate=review_rate,
            override_count=oversight.overridden_complaints,
            override_rate=share(oversight.overridden_complaints),
            overrides_by_agent=[
                AgentOverrideCountOut(agent=agent, count=count, rate=share(count))
                for agent, count in oversight.overrides_by_agent
            ],
            returned_work_orders=oversight.returned_work_orders,
        ),
    )
