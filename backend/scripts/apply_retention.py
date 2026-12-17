"""Delete citizen files past the retention period. Lists them only, unless --apply is given.

uv run python scripts/apply_retention.py
uv run python scripts/apply_retention.py --apply
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.services import retention
from app.support.files.storage import LocalFileStorage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="delete; cannot be undone")
    args = parser.parse_args()
    settings = get_settings()
    storage = LocalFileStorage(settings.file_storage_path)
    with Session(get_engine()) as session:
        files = retention.expired_files(session, storage, settings.file_retention_days)
        for file in files:
            print(f"complaint {file.complaint_id}: file {file.id} ({file.media_kind})")
        if args.apply:
            retention.delete_files(session, storage, files)
        verb = "Deleted" if args.apply else "Would delete"
        print(f"{verb} {len(files)} file(s) older than {settings.file_retention_days} days.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
