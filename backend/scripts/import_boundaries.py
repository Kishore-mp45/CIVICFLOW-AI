"""Import municipal jurisdiction boundaries from a GeoJSON FeatureCollection.

Run from the backend folder:
  uv run python scripts/import_boundaries.py --file path/to/boundaries.geojson
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.support.gis.boundaries import BoundaryImportError, import_boundaries_from_file


def main() -> int:
    parser = argparse.ArgumentParser(description="Import GeoJSON boundaries into PostGIS.")
    parser.add_argument("--file", required=True, type=Path, help="Path to a GeoJSON file.")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Deactivate existing active areas before importing.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate geometry and overlaps without writing to the database.",
    )
    args = parser.parse_args()

    try:
        with Session(get_engine()) as session:
            report = import_boundaries_from_file(
                session,
                args.file,
                replace_existing=args.replace,
                dry_run=args.dry_run,
            )
            if not args.dry_run:
                session.commit()
    except BoundaryImportError as exc:
        print(f"Boundary import failed: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"Dry run OK: {len(report.area_names)} valid boundaries checked.")
    else:
        print(
            f"Boundaries imported: {report.created} created, {report.updated} updated "
            f"({len(report.area_names)} total)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
