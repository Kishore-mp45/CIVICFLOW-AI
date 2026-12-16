"""Each integrity rule from SYSTEM_ARCHITECTURE.md, Section 12.4, proven against PostgreSQL."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    AgentRun,
    ComplaintFile,
    DepartmentResponsibility,
    DuplicateCandidate,
    Feedback,
    InformationRequest,
    Job,
    Notification,
    PolicyVersion,
    PriorityAssessment,
    ReviewTask,
    WorkOrderCitation,
)
from tests.conftest import make_department, make_user
from tests.factories import (
    add,
    make_area,
    make_category,
    make_chunk,
    make_complaint,
    make_config,
    make_policy_version,
    make_run,
    make_work_order,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def citizen(db: Session):
    return make_user(db, "citizen@example.com")


@pytest.fixture
def complaint(db: Session, citizen):
    return make_complaint(db, citizen)


@pytest.fixture
def department(db: Session):
    return make_department(db, "Roads")


def rejects(db: Session, statement, match: str | None = None) -> None:
    """The database must refuse `statement` (a callable). Uses a savepoint so the test goes on."""
    with pytest.raises((IntegrityError, DBAPIError), match=match), db.begin_nested():
        statement()


class TestComplaints:
    def test_each_gets_a_unique_reference_in_order(self, db: Session, citizen) -> None:
        first, second = make_complaint(db, citizen), make_complaint(db, citizen)
        assert first.reference.startswith("CF-") and len(first.reference) == 9
        assert first.reference != second.reference
        assert int(second.reference[3:]) == int(first.reference[3:]) + 1

    def test_a_reference_is_never_reused(self, db: Session, citizen) -> None:
        first = make_complaint(db, citizen)
        used = first.reference
        db.delete(first)
        db.flush()
        assert make_complaint(db, citizen).reference != used

    def test_new_complaints_start_as_submitted(self, db: Session, complaint) -> None:
        assert complaint.status == "SUBMITTED"

    def test_a_location_is_required(self, db: Session, citizen) -> None:
        rejects(
            db,
            lambda: add(
                db,
                type(make_complaint(db, citizen))(citizen_id=citizen.id, location_source="map_pin"),
            ),
        )

    def test_longitude_comes_first(self, db: Session, complaint) -> None:
        lon, lat = db.execute(
            text("SELECT ST_X(location), ST_Y(location) FROM complaints WHERE id = :i"),
            {"i": complaint.id},
        ).one()
        assert (lon, lat) == (78.05, 20.05)

    def test_only_srid_4326_is_accepted(self, db: Session, citizen) -> None:
        rejects(
            db,
            lambda: db.execute(
                text(
                    "INSERT INTO complaints (citizen_id, location, location_source) "
                    "VALUES (:c, ST_SetSRID(ST_MakePoint(1, 1), 3857), 'map_pin')"
                ),
                {"c": citizen.id},
            ),
            "SRID",
        )

    @pytest.mark.parametrize(
        ("column", "value"),
        [("status", "DONE"), ("location_source", "guess"), ("priority_level", "urgent")],
    )
    def test_unknown_values_are_refused(
        self, db: Session, citizen, column: str, value: str
    ) -> None:
        rejects(db, lambda: make_complaint(db, citizen, **{column: value}), "valid")

    def test_every_documented_status_is_accepted(self, db: Session, citizen) -> None:
        from app.db.models.constants import COMPLAINT_STATUSES

        for status in COMPLAINT_STATUSES:
            assert make_complaint(db, citizen, status=status).status == status

    def test_the_same_submission_twice_is_refused(self, db: Session, citizen) -> None:
        make_complaint(db, citizen, idempotency_key="abc")
        rejects(db, lambda: make_complaint(db, citizen, idempotency_key="abc"))

    def test_other_citizens_may_reuse_a_key_and_missing_keys_repeat(
        self, db: Session, citizen
    ) -> None:
        other = make_user(db, "other@example.com")
        make_complaint(db, citizen, idempotency_key="abc")
        make_complaint(db, other, idempotency_key="abc")
        make_complaint(db, citizen)
        make_complaint(db, citizen)

    def test_a_complaint_cannot_be_its_own_duplicate(self, db: Session, complaint) -> None:
        rejects(
            db,
            lambda: db.execute(
                text("UPDATE complaints SET primary_complaint_id = id WHERE id = :i"),
                {"i": complaint.id},
            ),
            "not_own_duplicate",
        )

    def test_a_duplicate_can_point_to_another_complaint(
        self, db: Session, citizen, complaint
    ) -> None:
        duplicate = make_complaint(
            db, citizen, primary_complaint_id=complaint.id, status="DUPLICATE"
        )
        assert duplicate.primary_complaint_id == complaint.id

    def test_descriptions_are_limited_to_5000_characters(self, db: Session, citizen) -> None:
        make_complaint(db, citizen, description="x" * 5000)
        rejects(
            db, lambda: make_complaint(db, citizen, description="x" * 5001), "description_length"
        )

    def test_the_jurisdiction_and_category_can_be_linked(self, db: Session, citizen) -> None:
        area, category = make_area(db), make_category(db)
        found = make_complaint(db, citizen, area_id=area.id, category_id=category.id)
        assert (found.area_id, found.category_id) == (area.id, category.id)


class TestFilesAndExtractions:
    def file(self, db: Session, complaint, citizen, **overrides):
        values = dict(
            complaint_id=complaint.id,
            uploaded_by=citizen.id,
            storage_key=f"k-{id(overrides)}-{len(overrides)}",
            original_name="photo.jpg",
            content_type="image/jpeg",
            media_kind="image",
            size_bytes=10,
            checksum_sha256="a" * 64,
        )
        values.update(overrides)
        return add(db, ComplaintFile(**values))

    def test_a_file_is_stored(self, db: Session, complaint, citizen) -> None:
        assert self.file(db, complaint, citizen).purpose == "complaint"

    def test_storage_keys_are_unique(self, db: Session, complaint, citizen) -> None:
        self.file(db, complaint, citizen, storage_key="same")
        rejects(db, lambda: self.file(db, complaint, citizen, storage_key="same"))

    @pytest.mark.parametrize(
        ("column", "value"), [("size_bytes", 0), ("media_kind", "video"), ("purpose", "other")]
    )
    def test_bad_values_are_refused(
        self, db: Session, complaint, citizen, column: str, value
    ) -> None:
        rejects(db, lambda: self.file(db, complaint, citizen, **{column: value}))

    def test_a_file_can_be_evidence_for_a_work_order(
        self, db: Session, complaint, citizen, department
    ) -> None:
        order = make_work_order(db, complaint, department.id)
        evidence = self.file(
            db, complaint, citizen, purpose="completion_evidence", work_order_id=order.id
        )
        assert evidence.work_order_id == order.id


class TestDuplicatesFeedbackAndRequests:
    def test_a_candidate_cannot_be_the_complaint_itself(self, db: Session, complaint) -> None:
        rejects(
            db,
            lambda: add(
                db,
                DuplicateCandidate(
                    complaint_id=complaint.id, candidate_id=complaint.id, candidate_is_open=True
                ),
            ),
            "not_self",
        )

    def test_a_pair_is_recorded_once(self, db: Session, citizen, complaint) -> None:
        other = make_complaint(db, citizen)
        add(
            db,
            DuplicateCandidate(
                complaint_id=complaint.id, candidate_id=other.id, candidate_is_open=True
            ),
        )
        rejects(
            db,
            lambda: add(
                db,
                DuplicateCandidate(
                    complaint_id=complaint.id, candidate_id=other.id, candidate_is_open=False
                ),
            ),
        )

    def test_candidates_start_undecided(self, db: Session, citizen, complaint) -> None:
        other = make_complaint(db, citizen)
        row = add(
            db,
            DuplicateCandidate(
                complaint_id=complaint.id, candidate_id=other.id, candidate_is_open=True
            ),
        )
        assert row.decision == "pending"

    def test_one_rating_per_complaint(self, db: Session, citizen, complaint) -> None:
        add(db, Feedback(complaint_id=complaint.id, citizen_id=citizen.id, rating=5))
        rejects(
            db,
            lambda: add(db, Feedback(complaint_id=complaint.id, citizen_id=citizen.id, rating=4)),
        )

    @pytest.mark.parametrize("rating", [0, 6, -1])
    def test_ratings_run_from_1_to_5(self, db: Session, citizen, complaint, rating: int) -> None:
        rejects(
            db,
            lambda: add(
                db, Feedback(complaint_id=complaint.id, citizen_id=citizen.id, rating=rating)
            ),
            "rating_range",
        )

    def test_a_repeated_step_cannot_ask_twice(self, db: Session, complaint) -> None:
        add(
            db,
            InformationRequest(
                complaint_id=complaint.id, question="Which street?", dedupe_key="run1:verify:1"
            ),
        )
        rejects(
            db,
            lambda: add(
                db,
                InformationRequest(
                    complaint_id=complaint.id, question="Which street?", dedupe_key="run1:verify:1"
                ),
            ),
        )

    def test_the_same_notification_is_never_made_twice(
        self, db: Session, citizen, complaint
    ) -> None:
        kw = dict(
            user_id=citizen.id,
            complaint_id=complaint.id,
            event_type="status",
            message="m",
            dedupe_key="status:1:2",
        )
        add(db, Notification(**kw))
        rejects(db, lambda: add(db, Notification(**kw)))


class TestJobs:
    def test_defaults(self, db: Session) -> None:
        job = add(db, Job(job_type="process_complaint", payload={"complaint_id": 1}))
        assert (job.status, job.attempts, job.max_attempts) == ("queued", 0, 3)

    def test_the_same_work_is_queued_once(self, db: Session) -> None:
        add(db, Job(job_type="process_complaint", dedupe_key="process:1"))
        rejects(db, lambda: add(db, Job(job_type="process_complaint", dedupe_key="process:1")))

    @pytest.mark.parametrize(
        "values", [{"status": "paused"}, {"attempts": -1}, {"max_attempts": 0}]
    )
    def test_bad_values_are_refused(self, db: Session, values: dict) -> None:
        rejects(db, lambda: add(db, Job(job_type="x", **values)))


class TestWorkflow:
    def test_a_complaint_has_one_active_run_at_a_time(self, db: Session, complaint) -> None:
        make_run(db, complaint, status="waiting")
        rejects(db, lambda: make_run(db, complaint, status="running"))

    def test_a_new_run_is_allowed_once_the_old_one_ends(self, db: Session, complaint) -> None:
        make_run(db, complaint, status="completed")
        make_run(db, complaint, status="failed")
        make_run(db, complaint, status="running")

    def test_every_run_has_its_own_thread_id(self, db: Session, complaint) -> None:
        first, second = make_run(db, complaint, status="completed"), make_run(db, complaint)
        assert first.thread_id != second.thread_id

    def test_agent_runs_check_agent_and_outcome(self, db: Session, complaint) -> None:
        run = make_run(db, complaint)
        add(
            db,
            AgentRun(
                workflow_run_id=run.id,
                agent="complaint",
                outcome="ok",
                output={"category": "pothole"},
            ),
        )
        rejects(
            db, lambda: add(db, AgentRun(workflow_run_id=run.id, agent="fifth-wheel", outcome="ok"))
        )
        rejects(
            db,
            lambda: add(db, AgentRun(workflow_run_id=run.id, agent="complaint", outcome="maybe")),
        )
        rejects(
            db,
            lambda: add(
                db, AgentRun(workflow_run_id=run.id, agent="complaint", outcome="ok", attempt=0)
            ),
        )

    def test_a_decided_review_needs_a_decision_a_reviewer_and_a_time(
        self, db: Session, complaint
    ) -> None:
        rejects(
            db,
            lambda: add(db, ReviewTask(complaint_id=complaint.id, status="decided")),
            "decided_has_details",
        )

    def test_a_decided_review_with_details_is_accepted(self, db: Session, complaint) -> None:
        staff = make_user(db, "staff@example.com", "staff")
        task = add(
            db,
            ReviewTask(
                complaint_id=complaint.id,
                status="decided",
                decision="approve",
                reviewer_id=staff.id,
                decided_at=datetime.now(UTC),
            ),
        )
        assert task.status == "decided"

    def test_review_decisions_are_limited(self, db: Session, complaint) -> None:
        rejects(db, lambda: add(db, ReviewTask(complaint_id=complaint.id, decision="shrug")))

    def test_a_repeated_step_cannot_open_two_reviews(self, db: Session, complaint) -> None:
        add(db, ReviewTask(complaint_id=complaint.id, dedupe_key="run1:department:0"))
        rejects(
            db,
            lambda: add(db, ReviewTask(complaint_id=complaint.id, dedupe_key="run1:department:0")),
        )


class TestPriority:
    def assessment(self, db: Session, complaint, config, **overrides):
        values = dict(
            complaint_id=complaint.id,
            config_version_id=config.id,
            factors={"severity": {"value": 0.5}},
            score=50,
            level="medium",
        )
        values.update(overrides)
        return add(db, PriorityAssessment(**values))

    def test_only_one_assessment_is_current(self, db: Session, complaint) -> None:
        config = make_config(db)
        self.assessment(db, complaint, config)
        rejects(db, lambda: self.assessment(db, complaint, config))

    def test_older_assessments_are_kept(self, db: Session, complaint) -> None:
        config = make_config(db)
        self.assessment(db, complaint, config, is_current=False)
        self.assessment(db, complaint, config, is_current=False)
        self.assessment(db, complaint, config)

    @pytest.mark.parametrize("score", [-1, 100.01])
    def test_the_score_stays_between_0_and_100(self, db: Session, complaint, score) -> None:
        rejects(
            db, lambda: self.assessment(db, complaint, make_config(db), score=score), "score_range"
        )

    def test_an_override_must_say_who_when_and_why(self, db: Session, complaint) -> None:
        config = make_config(db)
        rejects(
            db,
            lambda: self.assessment(db, complaint, config, override_level="high"),
            "override_has_details",
        )

    def test_a_full_override_is_accepted(self, db: Session, complaint) -> None:
        staff = make_user(db, "staff@example.com", "staff")
        row = self.assessment(
            db,
            complaint,
            make_config(db),
            override_level="high",
            override_reason="Near a school",
            overridden_by=staff.id,
            overridden_at=datetime.now(UTC),
        )
        assert (row.level, row.override_level) == ("medium", "high")  # the calculated level is kept


class TestWorkOrders:
    def test_gets_a_reference(self, db: Session, complaint, department) -> None:
        order = make_work_order(db, complaint, department.id)
        assert order.reference.startswith("WO-") and order.status == "OPEN"

    @pytest.mark.parametrize("active", ["OPEN", "IN_PROGRESS"])
    def test_a_complaint_has_one_active_work_order(
        self, db: Session, complaint, department, active: str
    ) -> None:
        make_work_order(db, complaint, department.id, status=active)
        rejects(db, lambda: make_work_order(db, complaint, department.id))

    def test_a_new_one_is_allowed_after_the_old_one_finishes(
        self, db: Session, complaint, department
    ) -> None:
        make_work_order(db, complaint, department.id, status="CANCELLED")
        make_work_order(db, complaint, department.id, status="COMPLETED", resolution_note="Done")
        make_work_order(db, complaint, department.id)

    def test_a_workflow_run_makes_one_work_order(
        self, db: Session, citizen, complaint, department
    ) -> None:
        run = make_run(db, complaint)
        make_work_order(db, complaint, department.id, status="CANCELLED", workflow_run_id=run.id)
        rejects(db, lambda: make_work_order(db, complaint, department.id, workflow_run_id=run.id))

    def test_manual_orders_need_no_run_and_can_repeat(
        self, db: Session, complaint, department
    ) -> None:
        make_work_order(db, complaint, department.id, status="CANCELLED")
        make_work_order(db, complaint, department.id, status="CANCELLED")

    def test_completing_needs_a_note(self, db: Session, complaint, department) -> None:
        rejects(
            db,
            lambda: make_work_order(db, complaint, department.id, status="COMPLETED"),
            "completed_has_note",
        )

    def test_a_target_date_is_optional(self, db: Session, complaint, department) -> None:
        assert make_work_order(db, complaint, department.id).target_date is None

    def test_a_policy_passage_is_cited_once(self, db: Session, complaint, department) -> None:
        order = make_work_order(db, complaint, department.id)
        chunk = make_chunk(db, make_policy_version(db))
        add(db, WorkOrderCitation(work_order_id=order.id, policy_chunk_id=chunk.id))
        rejects(
            db, lambda: add(db, WorkOrderCitation(work_order_id=order.id, policy_chunk_id=chunk.id))
        )

    def test_orders_cannot_be_created_for_missing_departments(self, db: Session, complaint) -> None:
        rejects(db, lambda: make_work_order(db, complaint, 987654))


class TestKnowledge:
    def test_only_an_indexed_version_can_be_active(self, db: Session) -> None:
        rejects(
            db,
            lambda: make_policy_version(db, is_active=True, status="uploaded"),
            "active_only_if_indexed",
        )

    def test_an_indexed_version_can_be_active(self, db: Session) -> None:
        assert make_policy_version(db, is_active=True, status="indexed").is_active

    def test_a_document_has_one_active_version(self, db: Session) -> None:
        first = make_policy_version(db, "v1", is_active=True, status="indexed")
        rejects(
            db,
            lambda: add(
                db,
                PolicyVersion(
                    document_id=first.document_id,
                    version_label="v2",
                    storage_key="k2",
                    content_type="application/pdf",
                    size_bytes=1,
                    checksum_sha256="0" * 64,
                    is_active=True,
                    status="indexed",
                ),
            ),
        )

    def test_version_labels_are_unique_within_a_document(self, db: Session) -> None:
        first = make_policy_version(db, "v1")
        rejects(
            db,
            lambda: add(
                db,
                PolicyVersion(
                    document_id=first.document_id,
                    version_label="v1",
                    storage_key="k3",
                    content_type="application/pdf",
                    size_bytes=1,
                    checksum_sha256="0" * 64,
                ),
            ),
        )

    def test_chunk_numbers_are_unique_within_a_version(self, db: Session) -> None:
        version = make_policy_version(db)
        make_chunk(db, version, 0)
        rejects(db, lambda: make_chunk(db, version, 0))


class TestConfiguration:
    def test_one_active_version_per_kind(self, db: Session) -> None:
        make_config(db, "scoring", 1, is_active=True)
        rejects(db, lambda: make_config(db, "scoring", 2, is_active=True))

    def test_different_kinds_can_each_be_active(self, db: Session) -> None:
        make_config(db, "scoring", 1, is_active=True)
        make_config(db, "review", 1, is_active=True)

    def test_version_numbers_are_unique_per_kind(self, db: Session) -> None:
        make_config(db, "scoring", 1)
        rejects(db, lambda: make_config(db, "scoring", 1))

    def test_unknown_kinds_are_refused(self, db: Session) -> None:
        rejects(db, lambda: make_config(db, "weather"), "kind_valid")


class TestJurisdictions:
    def test_a_valid_boundary_is_stored(self, db: Session) -> None:
        area = make_area(db)
        area_text = db.scalar(
            text("SELECT ST_AsText(boundary) FROM administrative_areas WHERE id = :i"),
            {"i": area.id},
        )
        assert area_text.startswith("MULTIPOLYGON")

    def test_a_self_crossing_boundary_is_refused(self, db: Session) -> None:
        bowtie = "MULTIPOLYGON(((0 0, 2 2, 2 0, 0 2, 0 0)))"
        rejects(db, lambda: make_area(db, "Bad", wkt=bowtie), "boundary_valid")

    def test_a_single_polygon_is_stored_as_a_multipolygon(self, db: Session) -> None:
        """PostGIS promotes it, so the boundary column always holds one geometry type."""
        area = make_area(db, "Plain", wkt="POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))")
        stored = db.scalar(
            text("SELECT GeometryType(boundary) FROM administrative_areas WHERE id = :i"),
            {"i": area.id},
        )
        assert stored == "MULTIPOLYGON"

    def test_a_point_is_not_accepted_as_a_boundary(self, db: Session) -> None:
        rejects(db, lambda: make_area(db, "Dot", wkt="POINT(1 1)"))

    def test_the_same_name_cannot_repeat_under_one_parent(self, db: Session) -> None:
        city = make_area(db, "City", "city")
        make_area(db, "Ward 1", "ward", parent=city)
        rejects(db, lambda: make_area(db, "Ward 1", "ward", parent=city))

    def test_top_level_areas_cannot_repeat_a_name_either(self, db: Session) -> None:
        make_area(db, "City", "city")
        rejects(db, lambda: make_area(db, "City", "city"))

    def test_the_same_ward_name_is_fine_in_different_zones(self, db: Session) -> None:
        north, south = make_area(db, "North", "zone"), make_area(db, "South", "zone")
        make_area(db, "Ward 1", "ward", parent=north)
        make_area(db, "Ward 1", "ward", parent=south)

    def test_responsibilities_are_unique_even_without_an_area(
        self, db: Session, department
    ) -> None:
        category = make_category(db)
        add(db, DepartmentResponsibility(category_id=category.id, department_id=department.id))
        rejects(
            db,
            lambda: add(
                db, DepartmentResponsibility(category_id=category.id, department_id=department.id)
            ),
        )

    def test_the_same_pair_may_be_limited_to_different_areas(self, db: Session, department) -> None:
        category, one, two = make_category(db), make_area(db, "A"), make_area(db, "B")
        add(
            db,
            DepartmentResponsibility(
                category_id=category.id, department_id=department.id, area_id=one.id
            ),
        )
        add(
            db,
            DepartmentResponsibility(
                category_id=category.id, department_id=department.id, area_id=two.id
            ),
        )

    def test_category_names_are_unique(self, db: Session) -> None:
        make_category(db, "Garbage")
        rejects(db, lambda: make_category(db, "Garbage"))


class TestSpatialIndexes:
    """The map and jurisdiction queries must be able to use the GiST indexes."""

    def plan(self, db: Session, sql: str) -> str:
        db.execute(text("SET LOCAL enable_seqscan = off"))
        return "\n".join(row[0] for row in db.execute(text("EXPLAIN " + sql)))

    def test_nearby_complaints_use_the_index(self, db: Session, citizen) -> None:
        make_complaint(db, citizen)
        plan = self.plan(
            db,
            "SELECT id FROM complaints WHERE location && ST_MakeEnvelope(78, 20, 78.1, 20.1, 4326)",
        )
        assert "ix_complaints_location" in plan

    def test_finding_the_area_for_a_point_uses_the_index(self, db: Session) -> None:
        make_area(db)
        plan = self.plan(
            db,
            "SELECT id FROM administrative_areas WHERE ST_Covers(boundary, ST_SetSRID(ST_MakePoint(78.05, 20.05), 4326))",
        )
        assert "ix_administrative_areas_boundary" in plan

    def test_the_point_is_found_inside_its_area(self, db: Session) -> None:
        area = make_area(db)
        found = db.scalar(
            text(
                "SELECT id FROM administrative_areas WHERE ST_Covers(boundary, ST_SetSRID(ST_MakePoint(78.05, 20.05), 4326))"
            )
        )
        assert found == area.id

    def test_a_point_on_the_edge_still_counts_as_inside(self, db: Session) -> None:
        area = make_area(db)
        found = db.scalar(
            text(
                "SELECT id FROM administrative_areas WHERE ST_Covers(boundary, ST_SetSRID(ST_MakePoint(78.0, 20.05), 4326))"
            )
        )
        assert found == area.id
