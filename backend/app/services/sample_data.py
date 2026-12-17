"""Fictional development data, clearly labelled SAMPLE. Never used in production."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import REPO_ROOT, Settings
from app.db.models import (
    AdministrativeArea,
    Category,
    Department,
    DepartmentResponsibility,
    User,
)
from app.services import admin_users, audit, configuration

AREAS_FILE = REPO_ROOT / "sample-data" / "areas.json"
SAMPLE_PREFIX = "[SAMPLE] "

DEPARTMENTS = [
    f"{SAMPLE_PREFIX}{name}"
    for name in ("Roads and Potholes", "Sanitation", "Drainage", "Street Lighting", "Water Supply")
]

# Initial list from FR-18. The real list is still pending (PC-01).
CATEGORIES = [
    ("Pothole", "Roads and Potholes"),
    ("Garbage", "Sanitation"),
    ("Drainage", "Drainage"),
    ("Streetlight", "Street Lighting"),
    ("Water leakage", "Water Supply"),
    ("Other", None),
]

# (email, role, department)
USERS = [
    ("sample.admin@example.com", "admin", None),
    ("sample.staff@example.com", "staff", None),
    ("sample.officer.roads@example.com", "officer", "Roads and Potholes"),
    ("sample.officer.water@example.com", "officer", "Water Supply"),
    ("sample.citizen@example.com", "citizen", None),
]

# Illustrative only. The real factors and weights are the municipality's to decide (PC-05).
SCORING = {
    "factor_weights": {
        "severity": 3,
        "safety_risk": 3,
        "location_sensitivity": 2,
        "people_affected": 2,
        "duration": 1,
        "recurrence": 1,
        "report_count": 1,
        "environmental_conditions": 1,
    },
    "rating_scale": {"none": 0, "low": 0.33, "medium": 0.66, "high": 1},
    "level_boundaries": {"medium": 25, "high": 50, "critical": 75},
}
REVIEW = {
    "confidence_thresholds": {
        agent: 0.7
        for agent in ("complaint", "verification", "prioritization", "department", "resolution")
    },
    "review_every_work_order": True,
    "max_agent_retries": 2,
}
DUPLICATES = {"distance_m": 50, "window_days": 14}


class SampleDataRefusedError(RuntimeError):
    """The seed was asked to run where it must not."""


@dataclass
class SeedReport:
    created: dict[str, int] = field(default_factory=dict)
    # One-time codes, shown once, for sample users who have no password yet.
    reset_codes: dict[str, tuple[str, datetime]] = field(default_factory=dict)

    def count(self, what: str) -> None:
        self.created[what] = self.created.get(what, 0) + 1


def _load_areas() -> list[dict[str, Any]]:
    areas: list[dict[str, Any]] = json.loads(AREAS_FILE.read_text(encoding="utf-8"))["areas"]
    return areas


def seed(session: Session, settings: Settings, *, dev_password: str | None = None) -> SeedReport:
    """Add whatever sample data is missing. Safe to run again."""
    if settings.app_env == "production":
        raise SampleDataRefusedError("Sample data must never be loaded in production.")
    report = SeedReport()

    departments: dict[str, Department] = {}
    for full_name in DEPARTMENTS:
        department = session.scalars(select(Department).where(Department.name == full_name)).first()
        if department is None:
            department = Department(name=full_name)
            session.add(department)
            report.count("departments")
        departments[full_name.removeprefix(SAMPLE_PREFIX)] = department
    session.flush()

    categories: dict[str, Category] = {}
    for order, (name, _dept) in enumerate(CATEGORIES):
        category = session.scalars(select(Category).where(Category.name == name)).first()
        if category is None:
            category = Category(
                name=name,
                sort_order=order,
                description="SAMPLE category (the real list is pending, PC-01)",
            )
            session.add(category)
            report.count("categories")
        categories[name] = category
    session.flush()

    for name, dept in CATEGORIES:
        if dept is None:
            continue
        exists = session.scalars(
            select(DepartmentResponsibility).where(
                DepartmentResponsibility.category_id == categories[name].id,
                DepartmentResponsibility.department_id == departments[dept].id,
                DepartmentResponsibility.area_id.is_(None),
            )
        ).first()
        if exists is None:
            session.add(
                DepartmentResponsibility(
                    category_id=categories[name].id, department_id=departments[dept].id
                )
            )
            report.count("responsibilities")

    by_name: dict[str, AdministrativeArea] = {}
    for item in _load_areas():
        area = session.scalars(
            select(AdministrativeArea).where(AdministrativeArea.name == item["name"])
        ).first()
        if area is None:
            parent = by_name[item["parent"]] if item["parent"] else None
            area = AdministrativeArea(
                area_type=item["type"],
                name=item["name"],
                parent_id=parent.id if parent else None,
                boundary=WKTElement(item["wkt"], srid=4326),
            )
            session.add(area)
            session.flush()
            report.count("areas")
        by_name[item["name"]] = area

    admin: User | None = None
    for email, role, dept in USERS:
        user = session.scalars(select(User).where(User.email == email)).first()
        if user is None:
            user = User(
                email=email,
                role=role,
                department_id=departments[dept].id if dept else None,
                password_hash=security.hash_password(dev_password) if dev_password else None,
            )
            session.add(user)
            session.flush()
            report.count("users")
            audit.record(
                session,
                action="user.create",
                entity_type="user",
                entity_id=user.id,
                after={"role": role},
                reason="SAMPLE data",
            )
            if not dev_password:
                # The admin is created first, so it issues the codes (its own included).
                actor = admin or user
                code, expires = admin_users.issue_code(session, settings, user, actor)
                report.reset_codes[email] = (code, expires)
        if role == "admin" and admin is None:
            admin = user

    for kind, content in (("scoring", SCORING), ("review", REVIEW), ("duplicates", DUPLICATES)):
        if configuration.get_active(session, kind) is None:
            session.commit()  # publish() manages its own transaction
            configuration.publish(
                session,
                kind=kind,
                content=content,
                actor=None,
                note="SAMPLE values for development only",
                is_sample=True,
            )
            report.count("config_versions")

    session.commit()
    return report
