"""Add the KCT campus area (Coimbatore) so that live and backup locations resolve in the demo.

Run from the backend folder (safe to run again; refuses in production):
  uv run python scripts/add_demo_area.py

The boundary is an approximate rectangle around the campus and a little beyond it, drawn by hand
for the demo. It is NOT an official ward boundary (PC-03 is still open). Departments are matched
by category for the whole city (`area_id IS NULL`), so no extra responsibility rows are needed.
"""

from __future__ import annotations

import sys

from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import AdministrativeArea
from app.db.session import get_engine

NAME = "KCT Campus, Coimbatore"
# Longitude first (SRID 4326): lon 76.970 to 77.000, lat 11.065 to 11.090.
WKT = "MULTIPOLYGON(((76.970 11.065, 77.000 11.065, 77.000 11.090, 76.970 11.090, 76.970 11.065)))"


def main() -> int:
    if get_settings().app_env == "production":
        print("Refusing to add demo data in production.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session:
        existing = session.scalars(
            select(AdministrativeArea).where(AdministrativeArea.name == NAME)
        ).first()
        if existing is not None:
            print(f"Already present (id {existing.id}).")
            return 0
        area = AdministrativeArea(
            area_type="city", name=NAME, parent_id=None, boundary=WKTElement(WKT, srid=4326)
        )
        session.add(area)
        session.commit()
        print(f"Added '{NAME}' (id {area.id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
