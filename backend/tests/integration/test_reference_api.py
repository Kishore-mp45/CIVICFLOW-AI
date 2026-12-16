import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditLog
from tests.conftest import csrf, make_department, make_user, sign_in
from tests.factories import make_area, make_category, make_complaint, make_work_order

pytestmark = pytest.mark.integration

API = "/api/v1"


@pytest.fixture
def admin(client: TestClient, db: Session):
    user = make_user(db, "admin@example.com", "admin")
    sign_in(client, "admin@example.com")
    return user


def actions(db: Session, prefix: str) -> list[str]:
    return list(
        db.scalars(
            select(AuditLog.action).where(AuditLog.action.like(f"{prefix}%")).order_by(AuditLog.id)
        )
    )


class TestPublicCategories:
    def test_any_signed_in_user_sees_active_categories_in_order(
        self, client: TestClient, db: Session
    ) -> None:
        make_category(db, "Zebra crossing")
        first = make_category(db, "Garbage")
        first.sort_order = -0  # keep default order by name
        retired = make_category(db, "Retired")
        retired.is_active = False
        db.flush()
        make_user(db, "citizen@example.com")
        sign_in(client, "citizen@example.com")
        body = client.get(f"{API}/categories").json()
        assert [c["name"] for c in body] == ["Garbage", "Zebra crossing"]
        assert set(body[0]) == {"id", "name", "description"}  # nothing internal is shown

    def test_sort_order_comes_before_the_name(self, client: TestClient, db: Session) -> None:
        late = make_category(db, "Alpha")
        late.sort_order = 5
        make_category(db, "Beta")
        db.flush()
        make_user(db, "c@example.com")
        sign_in(client, "c@example.com")
        assert [c["name"] for c in client.get(f"{API}/categories").json()] == ["Beta", "Alpha"]

    def test_signed_out_visitors_are_turned_away(self, client: TestClient) -> None:
        assert client.get(f"{API}/categories").status_code == 401


class TestCategories:
    def test_create(self, client: TestClient, db: Session, admin) -> None:
        response = client.post(
            f"{API}/admin/categories",
            json={"name": "  Pothole  ", "description": "Road holes", "sort_order": 2},
            headers=csrf(client),
        )
        assert response.status_code == 201
        assert response.json() | {"id": 0} == {
            "id": 0,
            "name": "Pothole",
            "description": "Road holes",
            "is_active": True,
            "sort_order": 2,
        }
        assert actions(db, "category") == ["category.create"]

    @pytest.mark.parametrize("name", ["", "   ", "x" * 101])
    def test_bad_names_are_refused(self, client: TestClient, admin, name: str) -> None:
        assert (
            client.post(
                f"{API}/admin/categories", json={"name": name}, headers=csrf(client)
            ).status_code
            == 422
        )

    def test_a_name_cannot_repeat_whatever_the_capitals(
        self, client: TestClient, db: Session, admin
    ) -> None:
        make_category(db, "Garbage")
        response = client.post(
            f"{API}/admin/categories", json={"name": "GARBAGE"}, headers=csrf(client)
        )
        assert response.status_code == 409
        assert response.json()["code"] == "name_taken" and "name" in response.json()["fields"]

    def test_update_rename_and_clear_the_description(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category = make_category(db, "Old")
        category.description = "something"
        db.flush()
        response = client.patch(
            f"{API}/admin/categories/{category.id}",
            json={"name": "New", "description": None},
            headers=csrf(client),
        )
        assert response.status_code == 200
        assert (response.json()["name"], response.json()["description"]) == ("New", None)

    def test_a_rename_cannot_collide_but_keeping_the_name_is_fine(
        self, client: TestClient, db: Session, admin
    ) -> None:
        make_category(db, "Garbage")
        other = make_category(db, "Drainage")
        assert (
            client.patch(
                f"{API}/admin/categories/{other.id}", json={"name": "garbage"}, headers=csrf(client)
            ).status_code
            == 409
        )
        assert (
            client.patch(
                f"{API}/admin/categories/{other.id}",
                json={"name": "drainage"},
                headers=csrf(client),
            ).status_code
            == 200
        )

    def test_null_does_not_blank_required_fields(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category = make_category(db, "Keep")
        body = client.patch(
            f"{API}/admin/categories/{category.id}",
            json={"name": None, "is_active": None},
            headers=csrf(client),
        ).json()
        assert (body["name"], body["is_active"]) == ("Keep", True)

    def test_deactivating_hides_it_from_citizens_but_keeps_it(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category = make_category(db, "Old")
        assert (
            client.patch(
                f"{API}/admin/categories/{category.id}",
                json={"is_active": False},
                headers=csrf(client),
            ).json()["is_active"]
            is False
        )
        assert [c["name"] for c in client.get(f"{API}/categories").json()] == []
        assert "Old" in [c["name"] for c in client.get(f"{API}/admin/categories").json()]

    def test_a_deactivated_category_keeps_its_complaints(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category = make_category(db, "Old")
        complaint = make_complaint(db, make_user(db, "c@example.com"), category_id=category.id)
        client.patch(
            f"{API}/admin/categories/{category.id}", json={"is_active": False}, headers=csrf(client)
        )
        db.refresh(complaint)
        assert complaint.category_id == category.id

    def test_a_change_that_changes_nothing_is_not_audited(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category = make_category(db, "Same")
        client.patch(
            f"{API}/admin/categories/{category.id}", json={"name": "Same"}, headers=csrf(client)
        )
        assert actions(db, "category") == []

    def test_changes_are_audited_with_before_and_after(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category = make_category(db, "Before")
        client.patch(
            f"{API}/admin/categories/{category.id}", json={"name": "After"}, headers=csrf(client)
        )
        entry = db.scalars(select(AuditLog).where(AuditLog.action == "category.update")).one()
        assert (entry.before["name"], entry.after["name"], entry.actor_id) == (
            "Before",
            "After",
            admin.id,
        )

    def test_there_is_no_way_to_delete(self, client: TestClient, db: Session, admin) -> None:
        category = make_category(db, "Keep")
        assert (
            client.delete(f"{API}/admin/categories/{category.id}", headers=csrf(client)).status_code
            == 405
        )

    def test_unknown_category(self, client: TestClient, admin) -> None:
        assert (
            client.patch(
                f"{API}/admin/categories/99999", json={"name": "x"}, headers=csrf(client)
            ).status_code
            == 404
        )


class TestDepartments:
    def test_create_and_list(self, client: TestClient, db: Session, admin) -> None:
        assert (
            client.post(
                f"{API}/admin/departments", json={"name": "Street Lighting"}, headers=csrf(client)
            ).status_code
            == 201
        )
        assert [d["name"] for d in client.get(f"{API}/admin/departments").json()] == [
            "Street Lighting"
        ]
        assert actions(db, "department") == ["department.create"]

    def test_names_are_unique_whatever_the_capitals(
        self, client: TestClient, db: Session, admin
    ) -> None:
        make_department(db, "Roads")
        assert (
            client.post(
                f"{API}/admin/departments", json={"name": "roads"}, headers=csrf(client)
            ).json()["code"]
            == "name_taken"
        )

    def test_rename(self, client: TestClient, db: Session, admin) -> None:
        department = make_department(db, "Old name")
        assert (
            client.patch(
                f"{API}/admin/departments/{department.id}",
                json={"name": "New name"},
                headers=csrf(client),
            ).json()["name"]
            == "New name"
        )

    def test_an_empty_department_can_be_deactivated_and_reactivated(
        self, client: TestClient, db: Session, admin
    ) -> None:
        department = make_department(db, "Quiet")
        off = client.patch(
            f"{API}/admin/departments/{department.id}",
            json={"is_active": False},
            headers=csrf(client),
        )
        assert off.json()["is_active"] is False
        assert (
            client.patch(
                f"{API}/admin/departments/{department.id}",
                json={"is_active": True},
                headers=csrf(client),
            ).json()["is_active"]
            is True
        )

    @pytest.mark.parametrize("status", ["OPEN", "IN_PROGRESS"])
    def test_a_department_with_open_work_cannot_be_deactivated(
        self, client: TestClient, db: Session, admin, status: str
    ) -> None:
        department = make_department(db, "Busy")
        make_work_order(
            db, make_complaint(db, make_user(db, "c@example.com")), department.id, status=status
        )
        response = client.patch(
            f"{API}/admin/departments/{department.id}",
            json={"is_active": False},
            headers=csrf(client),
        )
        assert response.status_code == 409 and response.json()["code"] == "department_in_use"
        assert "1 open work order." in response.json()["message"]
        db.refresh(department)
        assert department.is_active is True

    def test_finished_or_returned_work_does_not_block_it(
        self, client: TestClient, db: Session, admin
    ) -> None:
        department = make_department(db, "Done")
        complaint = make_complaint(db, make_user(db, "c@example.com"))
        make_work_order(db, complaint, department.id, status="CANCELLED")
        make_work_order(db, complaint, department.id, status="COMPLETED", resolution_note="Fixed")
        assert (
            client.patch(
                f"{API}/admin/departments/{department.id}",
                json={"is_active": False},
                headers=csrf(client),
            ).status_code
            == 200
        )

    def test_the_message_counts_several_orders(
        self, client: TestClient, db: Session, admin
    ) -> None:
        department = make_department(db, "Very busy")
        citizen = make_user(db, "c@example.com")
        for _ in range(2):
            make_work_order(db, make_complaint(db, citizen), department.id)
        message = client.patch(
            f"{API}/admin/departments/{department.id}",
            json={"is_active": False},
            headers=csrf(client),
        ).json()["message"]
        assert "2 open work orders." in message

    def test_renaming_is_allowed_while_busy(self, client: TestClient, db: Session, admin) -> None:
        department = make_department(db, "Busy")
        make_work_order(db, make_complaint(db, make_user(db, "c@example.com")), department.id)
        assert (
            client.patch(
                f"{API}/admin/departments/{department.id}",
                json={"name": "Busy 2"},
                headers=csrf(client),
            ).status_code
            == 200
        )


class TestResponsibilities:
    URL = f"{API}/admin/department-responsibilities"

    def test_create_and_list(self, client: TestClient, db: Session, admin) -> None:
        category, department = make_category(db), make_department(db)
        response = client.post(
            self.URL,
            json={"category_id": category.id, "department_id": department.id},
            headers=csrf(client),
        )
        assert response.status_code == 201 and response.json()["area_id"] is None
        assert len(client.get(self.URL).json()) == 1

    def test_it_can_be_limited_to_an_area(self, client: TestClient, db: Session, admin) -> None:
        category, department, area = make_category(db), make_department(db), make_area(db)
        body = {"category_id": category.id, "department_id": department.id, "area_id": area.id}
        assert client.post(self.URL, json=body, headers=csrf(client)).json()["area_id"] == area.id

    def test_the_same_one_twice_is_refused(self, client: TestClient, db: Session, admin) -> None:
        category, department = make_category(db), make_department(db)
        body = {"category_id": category.id, "department_id": department.id}
        client.post(self.URL, json=body, headers=csrf(client))
        again = client.post(self.URL, json=body, headers=csrf(client))
        assert again.status_code == 409 and again.json()["code"] == "responsibility_exists"

    def test_the_same_pair_in_different_areas_is_fine(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category, department = make_category(db), make_department(db)
        one, two = make_area(db, "A"), make_area(db, "B")
        for area in (one, two, None):
            body = {
                "category_id": category.id,
                "department_id": department.id,
                "area_id": area.id if area else None,
            }
            assert client.post(self.URL, json=body, headers=csrf(client)).status_code == 201

    @pytest.mark.parametrize("missing", ["category_id", "department_id", "area_id"])
    def test_unknown_or_inactive_references_are_named(
        self, client: TestClient, db: Session, admin, missing: str
    ) -> None:
        body = {
            "category_id": make_category(db).id,
            "department_id": make_department(db).id,
            "area_id": make_area(db).id,
        }
        body[missing] = 99999
        response = client.post(self.URL, json=body, headers=csrf(client))
        assert response.status_code == 422 and missing in response.json()["fields"]

    def test_inactive_categories_and_departments_are_refused(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category, department = make_category(db), make_department(db, active=False)
        response = client.post(
            self.URL,
            json={"category_id": category.id, "department_id": department.id},
            headers=csrf(client),
        )
        assert "department_id" in response.json()["fields"]

    def test_deactivate_hides_it_from_the_default_list(
        self, client: TestClient, db: Session, admin
    ) -> None:
        category, department = make_category(db), make_department(db)
        created = client.post(
            self.URL,
            json={"category_id": category.id, "department_id": department.id},
            headers=csrf(client),
        ).json()
        client.patch(f"{self.URL}/{created['id']}", json={"is_active": False}, headers=csrf(client))
        assert client.get(self.URL).json() == []
        assert len(client.get(self.URL, params={"include_inactive": "true"}).json()) == 1

    def test_filters(self, client: TestClient, db: Session, admin) -> None:
        c1, c2, d1, d2 = (
            make_category(db, "A"),
            make_category(db, "B"),
            make_department(db, "X"),
            make_department(db, "Y"),
        )
        for c, d in ((c1, d1), (c2, d1), (c2, d2)):
            client.post(
                self.URL, json={"category_id": c.id, "department_id": d.id}, headers=csrf(client)
            )
        assert len(client.get(self.URL, params={"category_id": c2.id}).json()) == 2
        assert len(client.get(self.URL, params={"department_id": d2.id}).json()) == 1

    def test_unknown_responsibility(self, client: TestClient, admin) -> None:
        assert (
            client.patch(
                f"{self.URL}/99999", json={"is_active": False}, headers=csrf(client)
            ).status_code
            == 404
        )

    def test_changes_are_audited(self, client: TestClient, db: Session, admin) -> None:
        category, department = make_category(db), make_department(db)
        created = client.post(
            self.URL,
            json={"category_id": category.id, "department_id": department.id},
            headers=csrf(client),
        ).json()
        client.patch(f"{self.URL}/{created['id']}", json={"is_active": False}, headers=csrf(client))
        assert actions(db, "responsibility") == ["responsibility.create", "responsibility.update"]


class TestPermissions:
    PATHS = [
        ("GET", f"{API}/admin/categories", None),
        ("POST", f"{API}/admin/categories", {"name": "x"}),
        ("PATCH", f"{API}/admin/categories/1", {"name": "x"}),
        ("GET", f"{API}/admin/departments", None),
        ("POST", f"{API}/admin/departments", {"name": "x"}),
        ("PATCH", f"{API}/admin/departments/1", {"name": "x"}),
        ("GET", f"{API}/admin/department-responsibilities", None),
        (
            "POST",
            f"{API}/admin/department-responsibilities",
            {"category_id": 1, "department_id": 1},
        ),
        ("PATCH", f"{API}/admin/department-responsibilities/1", {"is_active": False}),
    ]

    @pytest.mark.parametrize("role", ["citizen", "staff", "officer"])
    @pytest.mark.parametrize(("method", "path", "body"), PATHS)
    def test_only_admins_may_manage_reference_data(
        self, client: TestClient, db: Session, role: str, method: str, path: str, body
    ) -> None:
        make_user(db, f"{role}@example.com", role)
        sign_in(client, f"{role}@example.com")
        assert client.request(method, path, json=body, headers=csrf(client)).status_code == 403

    @pytest.mark.parametrize(("method", "path", "body"), PATHS)
    def test_signed_out_visitors_get_401(
        self, client: TestClient, method: str, path: str, body
    ) -> None:
        assert client.request(method, path, json=body).status_code == 401
