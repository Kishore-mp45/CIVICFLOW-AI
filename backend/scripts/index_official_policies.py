"""Index the official Coimbatore policy documents, reading only the pages the manifest lists.

Run from the backend folder (ChromaDB must be running, see docs/rag.md):

  uv run python scripts/index_official_policies.py index      # read, chunk, embed, store
  uv run python scripts/index_official_policies.py status     # what is stored
  uv run python scripts/index_official_policies.py activate   # make them searchable

`index` spends Sarvam credit (the listed pages only) and never activates anything, so the
chunks can be checked first. `activate` also withdraws any other active policy, such as the
fictional sample SOP, so that every citation comes from an official document.
Re-running `index` skips documents that are already indexed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Job, PolicyChunk, PolicyDocument, PolicyVersion, User
from app.db.session import get_engine
from app.jobs import queue
from app.processing.sarvam_client import SarvamClient
from app.support.files.storage import LocalFileStorage
from app.support.files.validation import IncomingFile
from app.support.rag import ingestion

MANIFEST = (
    Path(__file__).resolve().parents[2] / "sample-data" / "policies" / "official_documents.json"
)


def load_manifest() -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"]
    return documents


def find_actor(session: Session, email: str | None) -> User:
    query = select(User).where(User.role == "admin", User.is_active.is_(True)).order_by(User.id)
    if email:
        query = query.where(User.email == email)
    actor = session.scalars(query).first()
    if actor is None:
        raise SystemExit("No active Admin found. Create one with scripts/create_admin.py first.")
    return actor


def version_of(session: Session, title: str, label: str) -> PolicyVersion | None:
    return session.scalars(
        select(PolicyVersion)
        .join(PolicyDocument, PolicyDocument.id == PolicyVersion.document_id)
        .where(PolicyDocument.title == title, PolicyVersion.version_label == label)
    ).first()


def index_all(email: str | None, *, force: bool) -> int:
    settings = get_settings()
    storage = LocalFileStorage(settings.file_storage_path)
    sarvam = SarvamClient(settings)
    folder = MANIFEST.parent
    with Session(get_engine()) as session:
        actor = find_actor(session, email)
        for entry in load_manifest():
            title, label, pages = entry["title"], entry["version_label"], entry["pages"]
            version = version_of(session, title, label)
            if version is not None and version.status == "indexed" and not force:
                print(
                    f"skip   {title}: already indexed (version {version.id}); use --force to redo"
                )
                continue
            if version is None:
                data = (folder / entry["file"]).read_bytes()
                _, version = ingestion.upload_policy_version(
                    session,
                    settings,
                    storage,
                    title=title,
                    version_label=label,
                    incoming=IncomingFile(name=entry["file"], data=data),
                    actor=actor,
                )
                # Upload queues a job that would read every page. This run replaces it.
                job = session.scalars(
                    select(Job).where(Job.dedupe_key == f"index_policy:{version.id}")
                ).first()
                if job is not None:
                    queue.complete(session, job.id)
            print(f"index  {title}: {len(pages)} pages -> version {version.id} ...", flush=True)
            version = ingestion.index_policy_version(
                session,
                version_id=version.id,
                settings=settings,
                storage=storage,
                sarvam=sarvam,
                include_pages=pages,
            )
            count = session.scalar(
                select(func.count())
                .select_from(PolicyChunk)
                .where(PolicyChunk.version_id == version.id)
            )
            print(f"done   {title}: {count} chunks, status {version.status}")
    return 0


def status() -> int:
    with Session(get_engine()) as session:
        rows = session.execute(
            select(PolicyDocument, PolicyVersion)
            .join(PolicyVersion, PolicyVersion.document_id == PolicyDocument.id)
            .order_by(PolicyDocument.id, PolicyVersion.id)
        ).all()
        for document, version in rows:
            count = session.scalar(
                select(func.count())
                .select_from(PolicyChunk)
                .where(PolicyChunk.version_id == version.id)
            )
            state = "ACTIVE" if version.is_active else "inactive"
            label = f"{document.title} [{version.version_label}]"
            print(f"{version.id:>3} {state:<8} {version.status:<8} chunks={count:<4} {label}")
    return 0


def activate(email: str | None) -> int:
    official = {(e["title"], e["version_label"]) for e in load_manifest()}
    with Session(get_engine()) as session:
        actor = find_actor(session, email)
        for entry in load_manifest():
            version = version_of(session, entry["title"], entry["version_label"])
            if version is None or version.status != "indexed":
                raise SystemExit(f"{entry['title']} is not indexed yet. Run `index` first.")
        # Withdraw everything else first, then activate the official documents.
        for document, version in session.execute(
            select(PolicyDocument, PolicyVersion)
            .join(PolicyVersion, PolicyVersion.document_id == PolicyDocument.id)
            .where(PolicyVersion.is_active.is_(True))
        ).all():
            if (document.title, version.version_label) not in official:
                ingestion.deactivate_policy_version(session, version_id=version.id, actor=actor)
                print(f"withdrew {document.title} [{version.version_label}]")
        for entry in load_manifest():
            version = version_of(session, entry["title"], entry["version_label"])
            if version is not None and not version.is_active:
                ingestion.activate_policy_version(session, version_id=version.id, actor=actor)
                print(f"activated {entry['title']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("command", choices=["index", "status", "activate"])
    parser.add_argument(
        "--admin-email", help="Admin to record as the uploader (default: first active Admin)."
    )
    parser.add_argument(
        "--force", action="store_true", help="Read and index again even if already indexed."
    )
    args = parser.parse_args()
    if args.command == "index":
        return index_all(args.admin_email, force=args.force)
    if args.command == "activate":
        return activate(args.admin_email)
    return status()


if __name__ == "__main__":
    sys.exit(main())
