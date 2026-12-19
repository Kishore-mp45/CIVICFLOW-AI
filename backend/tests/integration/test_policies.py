"""Publish, retrieve, cite and withdraw a policy (P7-T01/07/09, AC-09, EC-16)."""

import io

import pytest
from pypdf import PdfWriter
from sqlalchemy.orm import Session

from app.api.routes.admin_policies import get_storage
from app.support.files.storage import LocalFileStorage
from app.support.files.validation import IncomingFile
from app.support.rag import ingestion
from app.support.rag.embeddings import FakeEmbeddingModel
from app.support.rag.retriever import RetrievalResult, retrieve_policy_passages
from app.support.rag.vector_store import InMemoryVectorStore, VectorStoreError
from tests.conftest import csrf, make_settings, make_user, sign_in
from tests.fakes import FakeSarvam

pytestmark = pytest.mark.integration


def pdf(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_publish_search_cite_and_withdraw(client, db: Session, tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)
    client.app.dependency_overrides[get_storage] = lambda: storage
    make_user(db, "admin@example.com", role="admin")
    make_user(db, "citizen@example.com")
    sign_in(client, "admin@example.com")
    uploaded = client.post(
        "/api/v1/admin/policies",
        data={"title": "Drain SOP", "version_label": "v1"},
        files={"file": ("sop.pdf", pdf(2), "application/pdf")},
        headers=csrf(client),
    )
    assert uploaded.status_code == 201, uploaded.text
    version_id = uploaded.json()["version"]["id"]

    sarvam = FakeSarvam()
    sarvam.document = sarvam.document.model_copy(
        update={"pages": ["# Lamps\n\nStreet lamp repair.", "# Drains\n\nClear blocked drains."]}
    )
    store, model = InMemoryVectorStore(), FakeEmbeddingModel()

    def search(query: str, **overrides) -> RetrievalResult:
        options = {"vector_store": store, "embedder": model, "min_vector_similarity": 0.0}
        return retrieve_policy_passages(
            db, query, settings=make_settings(), **{**options, **overrides}
        )

    ingestion.index_policy_version(
        db,
        version_id=version_id,
        settings=make_settings(),
        storage=storage,
        sarvam=sarvam,
        embedder=model,
        vector_store=store,
    )
    assert search("blocked drains").status == "none_found"  # indexed but not active

    base = f"/api/v1/admin/policies/versions/{version_id}"
    assert client.post(f"{base}/activate", headers=csrf(client)).status_code == 200
    found = search("blocked drains")
    assert found.status == "found"
    best = found.passages[0]
    assert (best.document_title, best.section, best.page_start) == ("Drain SOP", "Drains", 2)
    citation = client.get(f"/api/v1/policies/citations/{best.chunk_id}")
    assert citation.json()["page_start"] == 2
    assert search("passport renewal").status == "none_found"
    # Matching words alone is not enough: the passage must also be similar in meaning.
    assert search("blocked drains", min_vector_similarity=1.01).status == "none_found"

    class Down(InMemoryVectorStore):
        def query(self, *args, **kwargs):
            raise VectorStoreError("unreachable")

    assert search("blocked drains", vector_store=Down()).status == "failed"
    assert search("blocked drains", embedder=FakeEmbeddingModel(model_name="other")).status == (
        "failed"
    )

    assert client.post(f"{base}/deactivate", headers=csrf(client)).status_code == 200
    assert search("blocked drains").status == "none_found"
    assert client.post(f"{base}/deactivate", headers=csrf(client)).status_code == 409

    client.cookies.clear()
    sign_in(client, "citizen@example.com")
    assert client.get(f"/api/v1/policies/citations/{best.chunk_id}").status_code == 403
    assert client.post(f"{base}/activate", headers=csrf(client)).status_code == 403


def test_a_document_with_unreadable_pages_is_not_indexed(client, db: Session, tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)
    admin = make_user(db, "admin@example.com", role="admin")
    _, version = ingestion.upload_policy_version(
        db,
        make_settings(),
        storage,
        title="Partial",
        version_label="v1",
        incoming=IncomingFile(name="p.pdf", data=pdf(2)),
        actor=admin,
    )
    sarvam = FakeSarvam()
    sarvam.document = sarvam.document.model_copy(update={"pages_failed": 1})
    with pytest.raises(ValueError, match="could not be read"):
        ingestion.index_policy_version(
            db,
            version_id=version.id,
            settings=make_settings(),
            storage=storage,
            sarvam=sarvam,
            embedder=FakeEmbeddingModel(),
            vector_store=InMemoryVectorStore(),
        )
    assert version.status == "failed"


def test_only_the_chosen_pages_are_read_and_keep_their_page_numbers(
    client, db: Session, tmp_path
) -> None:
    storage = LocalFileStorage(tmp_path)
    client.app.dependency_overrides[get_storage] = lambda: storage
    make_user(db, "admin@example.com", role="admin")
    sign_in(client, "admin@example.com")
    uploaded = client.post(
        "/api/v1/admin/policies",
        data={"title": "Charter", "version_label": "v1"},
        files={"file": ("charter.pdf", pdf(6), "application/pdf")},
        headers=csrf(client),
    )
    version_id = uploaded.json()["version"]["id"]

    # Pages 2 and 5 are the ones needed. The fake reader returns one text per page it is sent.
    sarvam = FakeSarvam()
    sarvam.document = sarvam.document.model_copy(
        update={
            "pages": ["# Roads\n\nFill potholes in 10 days.", "# Lamps\n\nRepair lamps in 3 days."]
        }
    )
    sent_pages: list[int] = []
    original = sarvam.parse_document

    def spy(data: bytes, **kwargs):
        from pypdf import PdfReader

        sent_pages.append(len(PdfReader(io.BytesIO(data)).pages))
        return original(data, **kwargs)

    sarvam.parse_document = spy  # type: ignore[method-assign]
    store, model = InMemoryVectorStore(), FakeEmbeddingModel()
    ingestion.index_policy_version(
        db,
        version_id=version_id,
        settings=make_settings(),
        storage=storage,
        sarvam=sarvam,
        embedder=model,
        vector_store=store,
        include_pages=[2, 5],
    )

    assert sent_pages == [2]  # only the two chosen pages were sent, in one slice
    from sqlalchemy import select

    from app.db.models import PolicyChunk

    rows = db.scalars(
        select(PolicyChunk)
        .where(PolicyChunk.version_id == version_id)
        .order_by(PolicyChunk.chunk_index)
    ).all()
    assert [(row.section, row.page_start) for row in rows] == [("Roads", 2), ("Lamps", 5)]
