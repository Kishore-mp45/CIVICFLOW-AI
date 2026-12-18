import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.health import inspect_database
from app.db.models import (
    AdministrativeArea,
    Category,
    ConfigVersion,
    Department,
    DepartmentResponsibility,
    User,
)
from app.services import configuration
from app.services.configuration import ProductionConfigError
from app.services.sample_data import SAMPLE_PREFIX, SampleDataRefusedError, seed
from tests.conftest import make_settings, sign_in

pytestmark = pytest.mark.integration


def count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


class TestSeed:
    def test_loads_everything_once(self, db: Session, settings: Settings) -> None:
        report = seed(db, settings)
        assert report.created == {
            "departments": 5,
            "categories": 6,
            "responsibilities": 5,
            "areas": 7,
            "users": 5,
            "config_versions": 3,
        }
        assert (
            count(db, Department),
            count(db, Category),
            count(db, AdministrativeArea),
            count(db, User),
        ) == (5, 6, 7, 5)

    def test_running_it_again_adds_nothing(self, db: Session, settings: Settings) -> None:
        seed(db, settings)
        assert seed(db, settings).created == {}
        assert count(db, Department) == 5 and count(db, ConfigVersion) == 3

    def test_it_fills_in_only_what_is_missing(self, db: Session, settings: Settings) -> None:
        seed(db, settings)
        db.execute(text("DELETE FROM department_responsibilities"))
        assert seed(db, settings).created == {"responsibilities": 5}

    def test_departments_and_areas_are_labelled_sample(
        self, db: Session, settings: Settings
    ) -> None:
        seed(db, settings)
        names = list(db.scalars(select(Department.name))) + list(
            db.scalars(select(AdministrativeArea.name))
        )
        assert all(name.startswith(SAMPLE_PREFIX) for name in names)

    def test_categories_say_they_are_sample(self, db: Session, settings: Settings) -> None:
        seed(db, settings)
        assert all("SAMPLE" in (c.description or "") for c in db.scalars(select(Category)))

    def test_each_category_but_other_has_a_department(
        self, db: Session, settings: Settings
    ) -> None:
        seed(db, settings)
        pairs = {
            (c.name, d.name)
            for c, d in db.execute(
                select(Category, Department)
                .join(DepartmentResponsibility, DepartmentResponsibility.category_id == Category.id)
                .join(Department, Department.id == DepartmentResponsibility.department_id)
            )
        }
        assert ("Pothole", "[SAMPLE] Roads and Potholes") in pairs
        assert ("Water leakage", "[SAMPLE] Water Supply") in pairs
        assert not any(name == "Other" for name, _ in pairs)

    def test_every_child_area_lies_inside_its_parent(self, db: Session, settings: Settings) -> None:
        seed(db, settings)
        outside = db.scalar(
            text(
                "SELECT count(*) FROM administrative_areas c JOIN administrative_areas p ON p.id = c.parent_id "
                "WHERE NOT ST_Covers(p.boundary, c.boundary)"
            )
        )
        assert outside == 0

    def test_a_point_falls_in_exactly_one_ward(self, db: Session, settings: Settings) -> None:
        seed(db, settings)
        wards = db.scalars(
            text(
                "SELECT name FROM administrative_areas WHERE area_type = 'ward' "
                "AND ST_Covers(boundary, ST_SetSRID(ST_MakePoint(78.05, 20.15), 4326))"
            )
        ).all()
        assert wards == ["[SAMPLE] Ward N1"]

    def test_officers_belong_to_departments_and_others_do_not(
        self, db: Session, settings: Settings
    ) -> None:
        seed(db, settings)
        by_role = {u.email: (u.role, u.department_id) for u in db.scalars(select(User))}
        assert by_role["sample.officer.roads@example.com"][1] is not None
        assert by_role["sample.citizen@example.com"] == ("citizen", None)

    def test_the_configuration_is_marked_as_sample(self, db: Session, settings: Settings) -> None:
        seed(db, settings)
        rows = db.scalars(select(ConfigVersion)).all()
        assert len(rows) == 3 and all(r.is_sample and r.is_active for r in rows)

    def test_the_sample_configuration_blocks_a_production_start(
        self, db: Session, settings: Settings
    ) -> None:
        seed(db, settings)
        with pytest.raises(ProductionConfigError, match="SAMPLE"):
            configuration.check_production_config(db)

    def test_the_sample_configuration_is_valid(self, db: Session, settings: Settings) -> None:
        seed(db, settings)
        for kind in ("scoring", "review", "duplicates"):
            row = configuration.get_active(db, kind)
            assert configuration.validate_content(kind, row.content)


class TestSampleUsers:
    def test_without_a_password_each_user_gets_a_one_time_code(
        self, db: Session, settings: Settings
    ) -> None:
        report = seed(db, settings)
        assert len(report.reset_codes) == 5
        assert all(u.password_hash is None for u in db.scalars(select(User)))

    def test_the_codes_work(self, client: TestClient, db: Session, settings: Settings) -> None:
        code = seed(db, settings).reset_codes["sample.staff@example.com"][0]
        assert (
            client.post(
                "/api/v1/auth/password-reset", json={"code": code, "new_password": "sample-pass-1"}
            ).status_code
            == 204
        )
        sign_in(client, "sample.staff@example.com", "sample-pass-1")
        assert client.get("/api/v1/auth/me").json()["role"] == "staff"

    def test_a_development_password_signs_everyone_in_and_makes_no_codes(
        self, client: TestClient, db: Session, settings: Settings
    ) -> None:
        report = seed(db, settings, dev_password="dev-password-1")
        assert report.reset_codes == {}
        sign_in(client, "sample.officer.roads@example.com", "dev-password-1")
        assert client.get("/api/v1/auth/me").json()["department_id"] is not None

    def test_the_sample_admin_can_use_the_admin_screens(
        self, client: TestClient, db: Session, settings: Settings
    ) -> None:
        seed(db, settings, dev_password="dev-password-1")
        sign_in(client, "sample.admin@example.com", "dev-password-1")
        assert len(client.get("/api/v1/admin/categories").json()) == 6


class TestRefusals:
    def test_it_will_not_run_in_production(self, db: Session) -> None:
        production = make_settings(
            app_env="production", cookie_secure=True, allowed_origins=["https://example.com"]
        )
        with pytest.raises(SampleDataRefusedError):
            seed(db, production)
        assert count(db, Department) == 0


class TestDatabaseReport:
    def test_reports_versions_and_permissions(self, engine) -> None:
        report = inspect_database(engine)
        assert report.database.endswith("_test")
        assert report.postgis_version and report.postgis_version.startswith("3.")
        assert report.can_create_tables is True
        assert report.migration_revision == "0007"
        assert report.problems == []

    def test_changes_nothing(self, engine) -> None:
        inspect_database(engine)
        with engine.connect() as connection:
            assert (
                connection.scalar(text("SELECT to_regclass('_civicflow_permission_check')")) is None
            )
