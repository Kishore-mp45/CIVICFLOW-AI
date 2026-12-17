"""The worker's clean-up must never touch anything outside the upload folders."""

from pathlib import Path
from typing import Any

from app.support.files.storage import LocalFileStorage
from app.worker import cleanup_orphan_files


class _NoRecords:
    def scalars(self, _query: Any) -> list[str]:
        return []


def test_only_unreferenced_uploads_are_removed(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    storage.save("complaints/2026/12/left-over.jpg", b"x")
    storage.save("chroma/chroma.sqlite3", b"vector database")

    removed = cleanup_orphan_files(_NoRecords(), storage, older_than_seconds=-1)  # type: ignore[arg-type]

    assert removed == 1
    assert storage.read("chroma/chroma.sqlite3") == b"vector database"
