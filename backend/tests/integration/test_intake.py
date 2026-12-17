"""Complaint submission, the lifecycle, the job queue and the worker (Phase 5, backend)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.routes import complaints as complaint_routes
from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import (
    Complaint,
    ComplaintEvent,
    ComplaintFile,
    FileExtraction,
    Job,
    Notification,
    ReviewTask,
)
from app.jobs import queue
from app.main import create_app
from app.processing.pipeline import build_unified_input
from app.processing.sarvam_client import SarvamRateLimitedError, SarvamRejectedError
from app.services import lifecycle, retention, review
from app.support.files.storage import LocalFileStorage
from app.worker import Worker, cleanup_orphan_files
from tests.conftest import csrf, make_department, make_user, sign_in
from tests.factories import make_complaint, make_work_order
from tests.fakes import FakeSarvam

pytestmark = pytest.mark.integration
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FORM = {
    "description": "Big pothole near the market",
    "latitude": "20.15",
    "longitude": "78.05",
    "privacy_consent": "true",
}


def jpeg() -> bytes:
    return cv2.imencode(".jpg", np.full((60, 80, 3), 90, dtype=np.uint8))[1].tobytes()


@pytest.fixture
def storage(tmp_path: Path) -> LocalFileStorage:
    return LocalFileStorage(tmp_path / "files")


@pytest.fixture
def api(db: Session, settings: Settings, storage: LocalFileStorage):
    from app.core.config import get_settings
    from app.db.session import get_db

    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[complaint_routes.get_storage] = lambda: storage
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def citizen(api: TestClient, db: Session):
    user = make_user(db, "citizen@example.com")
    sign_in(api, "citizen@example.com")
    return user


def submit(api: TestClient, key: str = "key-12345678", files=None, **overrides):
    data = {**FORM, **overrides}
    return api.post(
        "/api/v1/complaints",
        data=data,
        files=files or [],
        headers={**csrf(api), "Idempotency-Key": key},
    )


class TestSafetyAndPrivacy:
    def test_nothing_is_saved_without_consent(self, api, db, citizen) -> None:
        response = submit(api, privacy_consent="false")
        assert response.status_code == 422 and response.json()["fields"]["privacy_consent"]
        assert db.scalars(select(Complaint)).all() == []

    def test_danger_to_life_alerts_staff_once(self, db) -> None:
        owner = make_user(db, "owner@example.com")
        make_user(db, "watch@example.com", role="staff")
        complaint = make_complaint(
            db, owner, description="Live wire on the road", status="PROCESSING"
        )
        for _ in range(2):
            task = review.open_review_task(db, complaint_id=complaint.id, dedupe_key="urgent-test")
        assert task.reasons[0] == "urgent_hazard"
        alert = db.scalars(
            select(Notification).where(Notification.event_type == "urgent_hazard")
        ).one()
        assert alert.event_type == "urgent_hazard" and complaint.reference in alert.message

    def test_old_files_are_deleted_only_after_the_retention_period(
        self, api, db, citizen, storage
    ) -> None:
        body = submit(api, files=[("files", ("hole.jpg", jpeg(), "image/jpeg"))]).json()
        db.execute(update(Complaint).values(status="CLOSED"))
        assert retention.expired_files(db, storage, 180) == []
        later = datetime.now(UTC) + timedelta(days=181)
        due = retention.expired_files(db, storage, 180, now=later)
        assert retention.delete_files(db, storage, due) == 1
        assert list(storage.keys()) == []
        assert api.get(f"/api/v1/files/{body['files'][0]['id']}").status_code == 404


class TestSubmission:
    def test_one_citizen_cannot_flood_the_ai_pipeline(self, api, db, citizen, settings) -> None:
        settings.complaint_rate_limit_per_user = 2
        codes = [submit(api, key=f"key-flood-{n}").status_code for n in range(3)]
        assert codes == [201, 201, 429]
        assert submit(api, key="key-flood-0").status_code == 200  # a retry still works
        assert len(db.scalars(select(Complaint)).all()) == 2

    def test_a_complaint_with_a_photo_is_saved_and_queued(self, api, db, citizen, storage) -> None:
        response = submit(api, files=[("files", ("hole.jpg", jpeg(), "image/jpeg"))])
        body = response.json()
        assert response.status_code == 201
        assert body["status"] == "SUBMITTED" and body["reference"].startswith("CF-")
        assert (body["latitude"], body["longitude"]) == (20.15, 78.05)
        assert body["priority_level"] is None and len(body["files"]) == 1
        job = db.scalars(select(Job)).one()
        assert job.job_type == "process_complaint" and job.payload["complaint_id"] == body["id"]
        assert len(list(storage.keys())) == 1

    def test_the_same_request_twice_makes_one_complaint(self, api, db, citizen) -> None:
        first, again = submit(api), submit(api)
        assert (first.status_code, again.status_code) == (201, 200)
        assert first.json()["id"] == again.json()["id"]
        assert (
            len(db.scalars(select(Complaint)).all()) == 1
            and len(db.scalars(select(Job)).all()) == 1
        )

    def test_a_refused_file_leaves_nothing_behind(self, api, db, citizen, storage) -> None:
        response = submit(api, files=[("files", ("x.jpg", b"MZ not a photo", "image/jpeg"))])
        assert response.status_code == 422 and response.json()["fields"]["files"]
        assert db.scalars(select(Complaint)).all() == [] and list(storage.keys()) == []

    def test_a_database_failure_removes_the_stored_files(
        self, api, db, citizen, storage, monkeypatch
    ) -> None:
        monkeypatch.setattr("app.services.complaint.queue.enqueue", lambda *a, **k: 1 / 0)
        response = submit(api, files=[("files", ("hole.jpg", jpeg(), "image/jpeg"))])
        assert response.status_code == 500
        assert list(storage.keys()) == [] and db.scalars(select(Complaint)).all() == []

    def test_a_full_disk_refuses_the_complaint_cleanly(
        self, api, db, citizen, storage, monkeypatch
    ) -> None:
        def full(*_: object) -> None:
            raise OSError("No space left on device")

        monkeypatch.setattr(storage, "save", full)
        response = submit(api, files=[("files", ("hole.jpg", jpeg(), "image/jpeg"))])
        assert response.status_code == 500 and "space" not in response.text
        assert db.scalars(select(Complaint)).all() == []

    @pytest.mark.parametrize("extra", [{"latitude": "95"}, {"description": ""}])
    def test_bad_forms_are_explained(self, api, citizen, extra) -> None:
        assert submit(api, **extra).status_code == 422

    def test_only_citizens_may_submit(self, api, db) -> None:
        make_user(db, "staff@example.com", "staff")
        sign_in(api, "staff@example.com")
        assert submit(api).status_code == 403


class TestPrivacy:
    def test_other_citizens_see_neither_complaint_nor_file(self, api, db, citizen) -> None:
        body = submit(api, files=[("files", ("hole.jpg", jpeg(), "image/jpeg"))]).json()
        file_id = body["files"][0]["id"]
        assert api.get(f"/api/v1/files/{file_id}").status_code == 200
        api.post("/api/v1/auth/logout")
        make_user(db, "other@example.com")
        sign_in(api, "other@example.com")
        assert api.get(f"/api/v1/complaints/{body['id']}").status_code == 404
        assert api.get(f"/api/v1/files/{file_id}").status_code == 404
        assert api.get("/api/v1/complaints").json()["total"] == 0

    def test_downloads_use_our_own_content_type(self, api, citizen) -> None:
        body = submit(api, files=[("files", ("renamed.jpg", jpeg(), "text/html"))]).json()
        headers = api.get(f"/api/v1/files/{body['files'][0]['id']}").headers
        assert (
            headers["content-type"] == "image/jpeg"
            and headers["x-content-type-options"] == "nosniff"
        )

    def test_citizens_never_see_ai_results(self, api, db, citizen) -> None:
        body = submit(api).json()
        db.execute(update(Complaint).values(priority_level="high", priority_score=77))
        db.flush()
        assert api.get(f"/api/v1/complaints/{body['id']}").json()["priority_score"] is None


class TestLifecycle:
    def test_withdrawing_works_and_is_recorded(self, api, db, citizen) -> None:
        cid = submit(api).json()["id"]
        assert (
            api.post(f"/api/v1/complaints/{cid}/withdraw", headers=csrf(api)).json()["status"]
            == "WITHDRAWN"
        )
        events = api.get(f"/api/v1/complaints/{cid}/timeline").json()
        assert [e["to_status"] for e in events] == ["SUBMITTED", "WITHDRAWN"]

    def test_withdrawing_after_work_was_assigned_is_refused(self, api, db, citizen) -> None:
        cid = submit(api).json()["id"]
        make_work_order(db, db.get(Complaint, cid), make_department(db).id)
        response = api.post(f"/api/v1/complaints/{cid}/withdraw", headers=csrf(api))
        assert response.status_code == 409 and response.json()["code"] == "work_assigned"

    def test_the_rules_of_the_table(self, db, settings) -> None:
        citizen, staff = make_user(db, "c@example.com"), make_user(db, "s@example.com", "staff")
        c = make_complaint(db, citizen)

        def move(to, actor, **kw):
            return lifecycle.change_status(db, complaint_id=c.id, to_status=to, actor=actor, **kw)

        with pytest.raises(AppError) as error:
            move("ASSIGNED", None)  # SUBMITTED cannot jump to ASSIGNED
        assert error.value.code == "invalid_transition"
        with pytest.raises(AppError) as error:
            move("PROCESSING", staff)  # only the system starts processing
        assert error.value.status_code == 403
        move("PROCESSING", None)
        move("UNDER_REVIEW", None)
        with pytest.raises(AppError) as error:
            move("REJECTED", staff)  # a reason is required
        assert error.value.fields == {"reason": "A reason is required."}
        move("REJECTED", staff, reason="Not a municipal matter")
        public = [
            e.message
            for e in db.scalars(select(ComplaintEvent).where(ComplaintEvent.visibility == "public"))
        ]
        assert any("Not a municipal matter" in m for m in public)
        with pytest.raises(AppError):
            move("PROCESSING", None)  # a rejected complaint stays rejected


class TestQueue:
    def test_a_job_is_taken_by_one_worker_only(self, db, settings) -> None:
        queue.enqueue(db, "t", {}, dedupe_key="once")
        assert queue.enqueue(db, "t", {}, dedupe_key="once") is False
        db.commit()
        assert queue.claim(db, "w1", settings) is not None
        assert queue.claim(db, "w2", settings) is None

    def test_failures_retry_with_a_delay_then_stop(self, db, settings) -> None:
        queue.enqueue(db, "t", {}, max_attempts=2)
        db.commit()
        job = queue.claim(db, "w", settings)
        assert queue.fail(db, job.id, "boom") is True
        assert queue.claim(db, "w", settings) is None  # waiting out the delay
        db.execute(update(Job).values(run_after=Job.created_at))  # pretend the delay has passed
        job = queue.claim(db, "w", settings)
        assert queue.fail(db, job.id, "boom again") is False
        assert db.get(Job, job.id).status == "failed"

    def test_a_job_left_running_by_a_dead_worker_is_recovered(self, db, settings) -> None:
        queue.enqueue(db, "t", {})
        db.commit()
        job = queue.claim(db, "dead-worker", settings)
        assert queue.claim(db, "w2", settings) is None
        db.execute(update(Job).values(locked_at=Job.created_at - timedelta(hours=1)))  # an old lock
        assert queue.claim(db, "w2", settings).id == job.id


class TestWorker:
    @pytest.fixture
    def setup(self, api, db, citizen, settings, storage):
        class Reuse:  # hands the test session to the worker without closing it
            def __enter__(self):
                return db

            def __exit__(self, *args):
                return False

        sarvam = FakeSarvam()
        worker = Worker(settings, storage, sarvam, lambda: Reuse(), worker_id="test")
        return worker, sarvam

    def full_complaint(self, api):
        files = [
            ("files", ("hole.jpg", jpeg(), "image/jpeg")),
            ("files", ("voice.mp3", (FIXTURES / "audio/en-IN.mp3").read_bytes(), "audio/mpeg")),
            (
                "files",
                ("note.pdf", (FIXTURES / "docs/complaint_en.pdf").read_bytes(), "application/pdf"),
            ),
        ]
        return submit(api, files=files).json()["id"]

    def test_every_file_type_becomes_one_unified_input(self, api, db, setup) -> None:
        worker, sarvam = setup
        cid = self.full_complaint(api)
        assert worker.run_once() is True
        queued = db.scalars(select(Job.job_type).where(Job.status == "queued")).all()
        assert queued == ["run_workflow"]  # handed on to the agents
        complaint = db.get(Complaint, cid)
        assert complaint.status == "PROCESSING"
        unified = build_unified_input(db, complaint)
        assert [p.kind for p in unified.parts] == [
            "text",
            "image_findings",
            "transcript",
            "document_text",
        ]
        assert unified.parts[2].language == "en-IN" and unified.has_usable_content
        assert sarvam.calls == ["describe_photo", "transcribe", "parse_document"]

    def test_running_it_again_does_not_redo_finished_work(self, api, db, setup) -> None:
        worker, sarvam = setup
        cid = self.full_complaint(api)
        worker.run_once()
        from app.processing.pipeline import process_complaint

        process_complaint(
            db, complaint_id=cid, settings=worker.settings, storage=worker.storage, sarvam=sarvam
        )
        assert len(sarvam.calls) == 3

    def test_a_withdrawn_complaint_is_left_alone(self, api, db, setup) -> None:
        worker, sarvam = setup
        cid = self.full_complaint(api)
        api.post(f"/api/v1/complaints/{cid}/withdraw", headers=csrf(api))
        worker.run_once()
        assert sarvam.calls == [] and db.get(Complaint, cid).status == "WITHDRAWN"

    def test_a_file_sarvam_rejects_does_not_stop_the_others(self, api, db, setup) -> None:
        worker, sarvam = setup
        sarvam.describe_photo = lambda *a, **k: (_ for _ in ()).throw(
            SarvamRejectedError("unreadable")
        )
        cid = self.full_complaint(api)
        worker.run_once()
        flags = {e.kind: e.quality_flags for e in db.scalars(select(FileExtraction))}
        assert flags["image_findings"] == ["processing_failed"] and flags["transcript"] == []
        assert db.get(Complaint, cid).status == "PROCESSING"

    def test_a_complaint_with_nothing_readable_goes_to_staff(self, api, db, setup) -> None:
        worker, sarvam = setup
        sarvam.transcript = sarvam.transcript.model_copy(update={"transcript": ""})
        cid = submit(
            api,
            description="",
            files=[("files", ("v.mp3", (FIXTURES / "audio/en-IN.mp3").read_bytes(), "audio/mpeg"))],
        ).json()["id"]
        worker.run_once()
        assert db.get(Complaint, cid).status == "UNDER_REVIEW"
        assert db.scalars(select(ReviewTask)).one().reasons == ["no_usable_content"]

    def test_a_busy_service_is_retried_and_credit_exhaustion_is_not(self, api, db, setup) -> None:
        worker, sarvam = setup
        cid = self.full_complaint(api)
        sarvam.error = SarvamRateLimitedError("busy")
        worker.run_once()
        job = db.scalars(select(Job)).one()
        assert (job.status, job.attempts) == ("queued", 1)
        from app.processing.sarvam_client import SarvamCreditsExhaustedError

        db.execute(update(Job).values(run_after=Job.created_at))
        sarvam.error = SarvamCreditsExhaustedError("no credits")
        worker.run_once()
        assert db.scalars(select(Job)).one().status == "failed"
        assert db.get(Complaint, cid).status == "UNDER_REVIEW"  # never lost

    def test_old_unreferenced_files_are_cleaned_up(self, api, db, setup, storage) -> None:
        worker, _ = setup
        self.full_complaint(api)
        storage.save("complaints/2026/12/orphan.jpg", b"x")
        assert cleanup_orphan_files(db, storage, older_than_seconds=-1) == 1
        assert len(list(storage.keys())) == 3  # the real ones stay
        assert len(db.scalars(select(ComplaintFile)).all()) == 3
