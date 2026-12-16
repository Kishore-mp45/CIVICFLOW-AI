import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.startup import run_startup_checks
from app.db.models import AuditLog, ConfigVersion
from app.main import create_app
from app.schemas.configuration import DuplicatesConfig, ReviewConfig, ScoringConfig
from app.services import configuration
from app.services.configuration import ConfigurationMissingError, ProductionConfigError
from tests.conftest import csrf, make_settings, make_user, sign_in

pytestmark = pytest.mark.integration

SCORING: dict[str, Any] = {
    "factor_weights": {"severity": 3, "safety_risk": 2, "report_count": 1},
    "rating_scale": {"none": 0, "low": 0.33, "medium": 0.66, "high": 1},
    "level_boundaries": {"medium": 25, "high": 50, "critical": 75},
}
REVIEW: dict[str, Any] = {
    "confidence_thresholds": {
        a: 0.7 for a in ("complaint", "verification", "prioritization", "department", "resolution")
    },
}
DUPLICATES: dict[str, Any] = {"distance_m": 50, "window_days": 14}


def bad(content: dict[str, Any], *path: Any, value: Any) -> dict[str, Any]:
    """A copy of `content` with one value changed."""
    clone = copy.deepcopy(content)
    target = clone
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return clone


class TestValidation:
    def test_the_example_values_are_accepted(self) -> None:
        for kind, content in (("scoring", SCORING), ("review", REVIEW), ("duplicates", DUPLICATES)):
            assert configuration.validate_content(kind, content)

    @pytest.mark.parametrize(
        ("content", "field"),
        [
            (bad(SCORING, "level_boundaries", "high", value=20), "content.level_boundaries"),
            (bad(SCORING, "level_boundaries", "critical", value=101), "content.level_boundaries"),
            (bad(SCORING, "level_boundaries", "medium", value=0), "content.level_boundaries"),
            (bad(SCORING, "factor_weights", value={"severity": 0}), "content"),
            (bad(SCORING, "factor_weights", value={}), "content"),
            (
                bad(SCORING, "factor_weights", "severity", value=-1),
                "content.factor_weights.severity",
            ),
            (bad(SCORING, "factor_weights", value={"Bad Name": 1}), "content"),
            (bad(SCORING, "rating_scale", "high", value=1.5), "content.rating_scale.high"),
            (bad(SCORING, "rating_scale", value={}), "content"),
            ({**SCORING, "surprise": 1}, "content.surprise"),
            ({k: v for k, v in SCORING.items() if k != "factor_weights"}, "content.factor_weights"),
        ],
    )
    def test_bad_scoring_values_are_refused_with_the_field_named(
        self, content: dict, field: str
    ) -> None:
        with pytest.raises(AppError) as error:
            configuration.validate_content("scoring", content)
        assert error.value.status_code == 422
        assert field in error.value.fields

    def test_review_needs_a_threshold_for_every_agent(self) -> None:
        content = copy.deepcopy(REVIEW)
        del content["confidence_thresholds"]["department"]
        with pytest.raises(AppError) as error:
            configuration.validate_content("review", content)
        assert "department" in str(error.value.fields)

    @pytest.mark.parametrize("value", [-0.1, 1.1])
    def test_review_thresholds_are_between_0_and_1(self, value: float) -> None:
        with pytest.raises(AppError):
            configuration.validate_content(
                "review", bad(REVIEW, "confidence_thresholds", "complaint", value=value)
            )

    def test_review_defaults_to_reviewing_every_work_order(self) -> None:
        assert ReviewConfig.model_validate(REVIEW).review_every_work_order is True

    @pytest.mark.parametrize(
        "content",
        [
            {"distance_m": 0, "window_days": 14},
            {"distance_m": 50, "window_days": 0},
            {"distance_m": 50, "window_days": 400},
            {"distance_m": 50},
        ],
    )
    def test_bad_duplicate_limits_are_refused(self, content: dict) -> None:
        with pytest.raises(AppError):
            configuration.validate_content("duplicates", content)

    def test_unknown_kinds_are_refused(self) -> None:
        with pytest.raises(AppError) as error:
            configuration.validate_content("weather", {})
        assert error.value.status_code == 404


class TestPublishing:
    def test_the_first_version_is_number_one_and_active(self, db: Session) -> None:
        row = configuration.publish(db, kind="scoring", content=SCORING, actor=None, note="first")
        assert (row.version, row.is_active, row.is_sample, row.note) == (1, True, False, "first")

    def test_a_new_version_replaces_the_old_but_keeps_it_unchanged(self, db: Session) -> None:
        first = configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        second = configuration.publish(
            db,
            kind="scoring",
            content=bad(SCORING, "factor_weights", "severity", value=9),
            actor=None,
        )
        db.refresh(first)
        assert (second.version, second.is_active) == (2, True)
        assert first.is_active is False
        assert first.content["factor_weights"]["severity"] == 3  # the old values are intact
        assert configuration.get_active(db, "scoring").id == second.id

    def test_only_one_version_is_ever_active(self, db: Session) -> None:
        for weight in (1, 2, 3):
            configuration.publish(
                db,
                kind="scoring",
                content=bad(SCORING, "factor_weights", "severity", value=weight),
                actor=None,
            )
        active = db.scalars(select(ConfigVersion).where(ConfigVersion.is_active.is_(True))).all()
        assert len(active) == 1 and active[0].version == 3

    def test_kinds_are_independent(self, db: Session) -> None:
        configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        configuration.publish(db, kind="review", content=REVIEW, actor=None)
        assert configuration.get_active(db, "scoring").version == 1
        assert configuration.get_active(db, "review").version == 1

    def test_invalid_values_are_not_saved(self, db: Session) -> None:
        with pytest.raises(AppError):
            configuration.publish(db, kind="scoring", content={"factor_weights": {}}, actor=None)
        assert configuration.get_active(db, "scoring") is None
        assert db.scalars(select(ConfigVersion)).all() == []

    def test_a_failed_publish_leaves_the_active_version_alone(self, db: Session) -> None:
        good = configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        with pytest.raises(AppError):
            configuration.publish(db, kind="scoring", content={"nonsense": True}, actor=None)
        assert configuration.get_active(db, "scoring").id == good.id

    def test_it_is_audited_with_who_and_what(self, db: Session) -> None:
        admin = make_user(db, "admin@example.com", "admin")
        configuration.publish(
            db, kind="duplicates", content=DUPLICATES, actor=admin, note="pilot values"
        )
        entry = db.scalars(select(AuditLog).where(AuditLog.action == "config.publish")).one()
        assert (entry.actor_id, entry.entity_id, entry.reason) == (
            admin.id,
            "duplicates:1",
            "pilot values",
        )
        assert entry.after["content"] == DUPLICATES and entry.before is None

    def test_the_audit_entry_names_the_version_it_replaced(self, db: Session) -> None:
        configuration.publish(db, kind="duplicates", content=DUPLICATES, actor=None)
        configuration.publish(
            db, kind="duplicates", content={"distance_m": 80, "window_days": 7}, actor=None
        )
        entries = db.scalars(
            select(AuditLog).where(AuditLog.action == "config.publish").order_by(AuditLog.id)
        ).all()
        assert entries[1].before == {"version": 1} and entries[1].after["version"] == 2

    def test_history_is_newest_first(self, db: Session) -> None:
        for days in (1, 2, 3):
            configuration.publish(
                db, kind="duplicates", content={"distance_m": 50, "window_days": days}, actor=None
            )
        assert [v.version for v in configuration.list_versions(db, "duplicates")] == [3, 2, 1]

    def test_the_database_refuses_two_active_versions(self, db: Session) -> None:
        configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        from sqlalchemy.exc import IntegrityError

        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(
                text(
                    "INSERT INTO config_versions (kind, version, content, is_active) VALUES ('scoring', 99, '{}', true)"
                )
            )


class TestReading:
    def test_typed_settings_come_with_their_version(self, db: Session) -> None:
        row = configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        settings, version = configuration.get_active_settings(db, "scoring", ScoringConfig)
        assert settings.level_boundaries.high == 50 and version.id == row.id

    def test_reading_when_nothing_is_set_is_a_clear_error(self, db: Session) -> None:
        with pytest.raises(ConfigurationMissingError) as error:
            configuration.get_active_settings(db, "duplicates", DuplicatesConfig)
        assert error.value.status_code == 503 and error.value.code == "configuration_missing"


class TestProductionSafety:
    """BR-16: sample scoring values must never run in production."""

    def test_missing_scoring_blocks_production(self, db: Session) -> None:
        with pytest.raises(ProductionConfigError, match="No active scoring"):
            configuration.check_production_config(db)

    def test_sample_scoring_blocks_production(self, db: Session) -> None:
        configuration.publish(db, kind="scoring", content=SCORING, actor=None, is_sample=True)
        with pytest.raises(ProductionConfigError, match="SAMPLE"):
            configuration.check_production_config(db)

    def test_confirmed_scoring_allows_production(self, db: Session) -> None:
        configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        configuration.check_production_config(db)

    def test_publishing_real_values_replaces_the_sample_ones(self, db: Session) -> None:
        configuration.publish(db, kind="scoring", content=SCORING, actor=None, is_sample=True)
        configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        configuration.check_production_config(db)

    def production_settings(self):
        return make_settings(
            app_env="production", cookie_secure=True, allowed_origins=["https://example.com"]
        )

    def test_the_application_refuses_to_start_in_production_with_sample_values(
        self, db: Session, engine, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        configuration.publish(db, kind="scoring", content=SCORING, actor=None, is_sample=True)
        db.commit()
        monkeypatch.setattr("app.core.startup.get_engine", lambda: db.get_bind())
        with (
            pytest.raises(ProductionConfigError),
            TestClient(create_app(self.production_settings())),
        ):
            pass

    def test_the_application_starts_in_production_with_confirmed_values(
        self, db: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        configuration.publish(db, kind="scoring", content=SCORING, actor=None)
        db.commit()
        monkeypatch.setattr("app.core.startup.get_engine", lambda: db.get_bind())
        with TestClient(create_app(self.production_settings())) as client:
            assert client.get("/api/v1/health").status_code == 200

    def test_development_never_runs_the_check(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def explode() -> None:
            raise AssertionError("must not touch the database")

        monkeypatch.setattr("app.core.startup.get_engine", explode)
        run_startup_checks(make_settings(app_env="development"))
        run_startup_checks(make_settings(app_env="test"))


class TestConfigApi:
    @pytest.fixture
    def admin(self, client: TestClient, db: Session):
        user = make_user(db, "admin@example.com", "admin")
        sign_in(client, "admin@example.com")
        return user

    def test_shows_each_kind_with_null_where_unset(self, client: TestClient, admin) -> None:
        body = client.get("/api/v1/admin/config").json()
        assert body == {"scoring": None, "review": None, "duplicates": None}

    def test_publishing_returns_the_new_version(self, client: TestClient, admin) -> None:
        response = client.post(
            "/api/v1/admin/config/scoring",
            json={"content": SCORING, "note": "go"},
            headers=csrf(client),
        )
        assert response.status_code == 201
        body = response.json()
        assert (body["version"], body["is_active"], body["is_sample"], body["created_by"]) == (
            1,
            True,
            False,
            admin.id,
        )
        assert client.get("/api/v1/admin/config").json()["scoring"]["version"] == 1

    def test_the_sample_flag_cannot_be_set_from_the_api(self, client: TestClient, admin) -> None:
        response = client.post(
            "/api/v1/admin/config/scoring",
            json={"content": SCORING, "is_sample": True},
            headers=csrf(client),
        )
        assert response.status_code == 422

    def test_history_lists_every_version(self, client: TestClient, admin) -> None:
        for days in (1, 2):
            client.post(
                "/api/v1/admin/config/duplicates",
                json={"content": {"distance_m": 50, "window_days": days}},
                headers=csrf(client),
            )
        history = client.get("/api/v1/admin/config/duplicates/versions").json()
        assert [(v["version"], v["is_active"]) for v in history] == [(2, True), (1, False)]

    def test_bad_values_return_field_errors(self, client: TestClient, admin) -> None:
        response = client.post(
            "/api/v1/admin/config/scoring",
            json={"content": bad(SCORING, "level_boundaries", "high", value=10)},
            headers=csrf(client),
        )
        assert (
            response.status_code == 422 and "content.level_boundaries" in response.json()["fields"]
        )

    def test_an_unknown_kind_is_a_404(self, client: TestClient, admin) -> None:
        assert (
            client.post(
                "/api/v1/admin/config/weather", json={"content": {}}, headers=csrf(client)
            ).status_code
            == 404
        )
        assert client.get("/api/v1/admin/config/weather/versions").status_code == 404

    @pytest.mark.parametrize("role", ["citizen", "staff", "officer"])
    def test_only_admins_may_use_it(self, client: TestClient, db: Session, role: str) -> None:
        make_user(db, f"{role}@example.com", role)
        sign_in(client, f"{role}@example.com")
        assert client.get("/api/v1/admin/config").status_code == 403
        assert (
            client.post(
                "/api/v1/admin/config/scoring", json={"content": SCORING}, headers=csrf(client)
            ).status_code
            == 403
        )
