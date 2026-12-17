"""AC-11 for data: scope filters never return another citizen's or department's records."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.permissions import Scope
from app.db.models import Complaint, ComplaintEvent, ComplaintFile, Department, Notification, User
from app.repositories import complaints, notifications, work_orders
from app.repositories.pagination import Page, escape_like, paginate
from app.repositories.scope import ScopeContext
from tests.conftest import make_department, make_user
from tests.factories import add, make_complaint, make_work_order

pytestmark = pytest.mark.integration


@dataclass
class World:
    citizen_a: User
    citizen_b: User
    staff: User
    admin: User
    roads: Department
    water: Department
    officer_roads: User
    officer_water: User
    a_with_roads_order: Complaint  # A1: active work order in Roads
    a_without_order: Complaint  # A2: nothing assigned yet
    a_moved: Complaint  # A3: first in Water (cancelled), now in Roads
    b_with_water_order: Complaint  # B1: active work order in Water


@pytest.fixture
def world(db: Session) -> World:
    a, b = make_user(db, "a@example.com"), make_user(db, "b@example.com")
    roads, water = make_department(db, "Roads"), make_department(db, "Water")
    a1 = make_complaint(db, a, description="Pothole on Main Street")
    a2 = make_complaint(db, a, description="Streetlight out")
    a3 = make_complaint(db, a, description="Water leak at 100% pressure")
    b1 = make_complaint(db, b, description="Garbage not collected")
    make_work_order(db, a1, roads.id)
    make_work_order(db, a3, water.id, status="CANCELLED")
    make_work_order(db, a3, roads.id)
    make_work_order(db, b1, water.id)
    return World(
        citizen_a=a,
        citizen_b=b,
        staff=make_user(db, "staff@example.com", "staff"),
        admin=make_user(db, "admin@example.com", "admin"),
        roads=roads,
        water=water,
        officer_roads=make_user(db, "o1@example.com", "officer", department=roads),
        officer_water=make_user(db, "o2@example.com", "officer", department=water),
        a_with_roads_order=a1,
        a_without_order=a2,
        a_moved=a3,
        b_with_water_order=b1,
    )


def own(user: User) -> ScopeContext:
    return ScopeContext(Scope.OWN, user.id)


def department(user: User) -> ScopeContext:
    return ScopeContext(Scope.DEPARTMENT, user.id, user.department_id)


def everything(user: User) -> ScopeContext:
    return ScopeContext(Scope.ALL, user.id)


def ids(page: Page) -> set[int]:
    return {item.id for item in page.items}


class TestComplaintScope:
    def test_a_citizen_sees_only_their_own(self, db: Session, world: World) -> None:
        mine = complaints.list_complaints(db, own(world.citizen_a))
        assert ids(mine) == {
            world.a_with_roads_order.id,
            world.a_without_order.id,
            world.a_moved.id,
        }
        assert mine.total == 3

    def test_another_citizen_sees_only_theirs(self, db: Session, world: World) -> None:
        assert ids(complaints.list_complaints(db, own(world.citizen_b))) == {
            world.b_with_water_order.id
        }

    def test_a_citizen_cannot_open_someone_elses_complaint(self, db: Session, world: World) -> None:
        assert complaints.get(db, own(world.citizen_b), world.a_with_roads_order.id) is None

    def test_a_citizen_can_open_their_own(self, db: Session, world: World) -> None:
        assert complaints.get(db, own(world.citizen_a), world.a_with_roads_order.id) is not None

    def test_a_missing_complaint_looks_the_same_as_a_hidden_one(
        self, db: Session, world: World
    ) -> None:
        hidden = complaints.get(db, own(world.citizen_b), world.a_with_roads_order.id)
        missing = complaints.get(db, own(world.citizen_b), 99999999)
        assert hidden is None and missing is None

    def test_staff_and_admin_see_everything(self, db: Session, world: World) -> None:
        for user in (world.staff, world.admin):
            assert complaints.list_complaints(db, everything(user)).total == 4

    def test_an_officer_sees_complaints_with_their_departments_work(
        self, db: Session, world: World
    ) -> None:
        roads = complaints.list_complaints(db, department(world.officer_roads))
        assert ids(roads) == {world.a_with_roads_order.id, world.a_moved.id}

    def test_a_department_still_sees_a_complaint_after_it_moved_away(
        self, db: Session, world: World
    ) -> None:
        # A3 was first handled by Water (cancelled) and is now with Roads. Water still sees it.
        water = complaints.list_complaints(db, department(world.officer_water))
        assert ids(water) == {world.b_with_water_order.id, world.a_moved.id}

    def test_an_officer_never_sees_complaints_with_no_work_in_their_department(
        self, db: Session, world: World
    ) -> None:
        assert (
            complaints.get(db, department(world.officer_roads), world.b_with_water_order.id) is None
        )
        assert complaints.get(db, department(world.officer_roads), world.a_without_order.id) is None

    def test_a_department_scope_without_a_department_sees_nothing(
        self, db: Session, world: World
    ) -> None:
        nobody = ScopeContext(Scope.DEPARTMENT, 1, None)
        assert complaints.list_complaints(db, nobody).total == 0

    def test_no_scope_sees_nothing(self, db: Session, world: World) -> None:
        assert complaints.list_complaints(db, ScopeContext(Scope.NONE, world.staff.id)).total == 0
        assert complaints.get(db, ScopeContext(Scope.NONE, 1), world.a_moved.id) is None

    def test_a_filter_cannot_widen_the_scope(self, db: Session, world: World) -> None:
        everyone_submitted = complaints.list_complaints(
            db, own(world.citizen_b), statuses=["SUBMITTED"]
        )
        assert ids(everyone_submitted) == {world.b_with_water_order.id}

    def test_look_up_by_reference_respects_scope(self, db: Session, world: World) -> None:
        reference = world.a_moved.reference
        assert complaints.get_by_reference(db, own(world.citizen_a), reference) is not None
        assert complaints.get_by_reference(db, own(world.citizen_b), reference) is None


class TestComplaintFilters:
    def test_by_status(self, db: Session, world: World) -> None:
        world.a_moved.status = "CLOSED"
        db.flush()
        closed = complaints.list_complaints(db, everything(world.staff), statuses=["CLOSED"])
        assert ids(closed) == {world.a_moved.id}

    def test_by_several_statuses(self, db: Session, world: World) -> None:
        world.a_moved.status = "CLOSED"
        world.a_without_order.status = "REJECTED"
        db.flush()
        page = complaints.list_complaints(
            db, everything(world.staff), statuses=["CLOSED", "REJECTED"]
        )
        assert ids(page) == {world.a_moved.id, world.a_without_order.id}

    def test_by_text_in_the_description_or_reference(self, db: Session, world: World) -> None:
        assert ids(complaints.list_complaints(db, everything(world.staff), search="pothole")) == {
            world.a_with_roads_order.id
        }
        by_reference = complaints.list_complaints(
            db, everything(world.staff), search=world.b_with_water_order.reference
        )
        assert ids(by_reference) == {world.b_with_water_order.id}

    def test_wildcard_characters_in_a_search_are_taken_literally(
        self, db: Session, world: World
    ) -> None:
        assert ids(complaints.list_complaints(db, everything(world.staff), search="100%")) == {
            world.a_moved.id
        }
        assert complaints.list_complaints(db, everything(world.staff), search="%").total == 1
        assert complaints.list_complaints(db, everything(world.staff), search="_").total == 0

    def test_by_dates(self, db: Session, world: World) -> None:
        world.a_moved.created_at = datetime.now(UTC) - timedelta(days=10)
        db.flush()
        cutoff = datetime.now(UTC) - timedelta(days=5)
        assert ids(complaints.list_complaints(db, everything(world.staff), created_to=cutoff)) == {
            world.a_moved.id
        }
        assert world.a_moved.id not in ids(
            complaints.list_complaints(db, everything(world.staff), created_from=cutoff)
        )

    def test_newest_first(self, db: Session, world: World) -> None:
        order = [c.id for c in complaints.list_complaints(db, everything(world.staff)).items]
        assert order == sorted(order, reverse=True)


class TestPagination:
    def test_pages_split_the_results_without_gaps_or_repeats(
        self, db: Session, world: World
    ) -> None:
        seen: list[int] = []
        for number in (1, 2):
            page = complaints.list_complaints(db, everything(world.staff), page=number, page_size=2)
            assert (page.total, page.page_count, len(page.items)) == (4, 2, 2)
            seen += [c.id for c in page.items]
        assert len(seen) == len(set(seen)) == 4

    def test_a_page_past_the_end_is_empty_but_reports_the_total(
        self, db: Session, world: World
    ) -> None:
        page = complaints.list_complaints(db, everything(world.staff), page=9, page_size=2)
        assert page.items == [] and page.total == 4

    def test_an_empty_result_has_one_page(self, db: Session) -> None:
        page = complaints.list_complaints(db, ScopeContext(Scope.OWN, 123456))
        assert (page.total, page.page_count, page.items) == (0, 1, [])

    @pytest.mark.parametrize(("page", "size"), [(0, 10), (-1, 10), (1, 0), (1, 101)])
    def test_bad_paging_values_are_refused(
        self, db: Session, world: World, page: int, size: int
    ) -> None:
        with pytest.raises(ValueError):
            complaints.list_complaints(db, everything(world.staff), page=page, page_size=size)

    def test_the_total_ignores_the_page(self, db: Session, world: World) -> None:
        from sqlalchemy import select

        from app.db.models import Complaint

        page = paginate(db, select(Complaint).order_by(Complaint.id), page=1, page_size=1)
        assert page.total == 4 and len(page.items) == 1

    def test_escape_like(self) -> None:
        assert escape_like("50%_off\\") == "50\\%\\_off\\\\"


class TestTimelineAndFiles:
    def events(self, db: Session, complaint) -> None:
        add(
            db,
            ComplaintEvent(
                complaint_id=complaint.id,
                event_type="status",
                message="Received",
                visibility="public",
            ),
        )
        add(
            db,
            ComplaintEvent(
                complaint_id=complaint.id,
                event_type="note",
                message="Looks like a repeat",
                visibility="internal",
            ),
        )

    def test_citizens_see_only_public_events(self, db: Session, world: World) -> None:
        self.events(db, world.a_moved)
        messages = [
            e.message for e in complaints.timeline(db, own(world.citizen_a), world.a_moved.id) or []
        ]
        assert messages == ["Received"]

    def test_staff_and_officers_also_see_internal_events(self, db: Session, world: World) -> None:
        self.events(db, world.a_moved)
        for context in (everything(world.staff), department(world.officer_roads)):
            assert [
                e.message for e in complaints.timeline(db, context, world.a_moved.id) or []
            ] == [
                "Received",
                "Looks like a repeat",
            ]

    def test_the_timeline_of_a_hidden_complaint_is_not_available(
        self, db: Session, world: World
    ) -> None:
        assert complaints.timeline(db, own(world.citizen_b), world.a_moved.id) is None

    def file(self, db: Session, complaint, user: User, key: str) -> ComplaintFile:
        return add(
            db,
            ComplaintFile(
                complaint_id=complaint.id,
                uploaded_by=user.id,
                storage_key=key,
                original_name="a.jpg",
                content_type="image/jpeg",
                media_kind="image",
                size_bytes=5,
                checksum_sha256="b" * 64,
            ),
        )

    def test_files_follow_the_complaints_visibility(self, db: Session, world: World) -> None:
        file = self.file(db, world.a_moved, world.citizen_a, "k1")
        assert complaints.get_file(db, own(world.citizen_a), file.id) is not None
        assert complaints.get_file(db, own(world.citizen_b), file.id) is None
        assert complaints.get_file(db, department(world.officer_roads), file.id) is not None
        assert complaints.get_file(db, department(world.officer_water), file.id) is not None
        other = self.file(db, world.a_without_order, world.citizen_a, "k2")
        assert complaints.get_file(db, department(world.officer_roads), other.id) is None

    def test_listing_files_of_a_hidden_complaint_is_refused(
        self, db: Session, world: World
    ) -> None:
        self.file(db, world.a_moved, world.citizen_a, "k3")
        assert complaints.files(db, own(world.citizen_b), world.a_moved.id) is None
        assert len(complaints.files(db, own(world.citizen_a), world.a_moved.id) or []) == 1


class TestWorkOrderScope:
    def test_staff_see_all_work_orders(self, db: Session, world: World) -> None:
        assert work_orders.list_work_orders(db, everything(world.staff)).total == 4

    def test_officers_see_only_their_departments(self, db: Session, world: World) -> None:
        water = work_orders.list_work_orders(db, department(world.officer_water))
        assert {w.department_id for w in water.items} == {world.water.id}
        assert water.total == 2  # the cancelled one for A3 and B1's

    def test_an_officer_cannot_open_another_departments_work_order(
        self, db: Session, world: World
    ) -> None:
        order = work_orders.list_work_orders(
            db, everything(world.staff), department_id=world.water.id
        ).items[0]
        assert work_orders.get(db, department(world.officer_roads), order.id) is None
        assert work_orders.get(db, department(world.officer_water), order.id) is not None

    def test_citizens_never_see_work_orders(self, db: Session, world: World) -> None:
        assert work_orders.list_work_orders(db, own(world.citizen_a)).total == 0
        assert work_orders.list_work_orders(db, ScopeContext(Scope.NONE, 1)).total == 0

    def test_a_department_scope_without_a_department_sees_nothing(
        self, db: Session, world: World
    ) -> None:
        assert work_orders.list_work_orders(db, ScopeContext(Scope.DEPARTMENT, 1, None)).total == 0

    def test_filters(self, db: Session, world: World) -> None:
        cancelled = work_orders.list_work_orders(
            db, everything(world.staff), statuses=["CANCELLED"]
        )
        assert cancelled.total == 1
        by_complaint = work_orders.list_work_orders(
            db, everything(world.staff), complaint_id=world.a_moved.id
        )
        assert by_complaint.total == 2

    def test_active_orders_are_counted_for_a_department(self, db: Session, world: World) -> None:
        assert work_orders.count_active_for_department(db, world.roads.id) == 2
        assert (
            work_orders.count_active_for_department(db, world.water.id) == 1
        )  # the cancelled one does not count


class TestNotifications:
    def note(self, db: Session, user: User, key: str, **kw) -> Notification:
        return add(
            db,
            Notification(user_id=user.id, event_type="status", message="m", dedupe_key=key, **kw),
        )

    def test_users_see_only_their_own(self, db: Session, world: World) -> None:
        self.note(db, world.citizen_a, "a1")
        self.note(db, world.citizen_b, "b1")
        assert notifications.list_for_user(db, world.citizen_a.id).total == 1
        assert notifications.list_for_user(db, world.citizen_b.id).total == 1

    def test_unread_filter_and_count(self, db: Session, world: World) -> None:
        self.note(db, world.citizen_a, "a1")
        self.note(db, world.citizen_a, "a2", read_at=datetime.now(UTC))
        assert notifications.unread_count(db, world.citizen_a.id) == 1
        assert notifications.list_for_user(db, world.citizen_a.id, unread_only=True).total == 1

    def test_marking_read_works_only_for_the_owner(self, db: Session, world: World) -> None:
        mine = self.note(db, world.citizen_a, "a1")
        assert notifications.mark_read(db, world.citizen_b.id, mine.id) is False
        assert notifications.unread_count(db, world.citizen_a.id) == 1
        assert notifications.mark_read(db, world.citizen_a.id, mine.id) is True
        assert notifications.unread_count(db, world.citizen_a.id) == 0

    def test_marking_read_twice_keeps_the_first_time(self, db: Session, world: World) -> None:
        mine = self.note(db, world.citizen_a, "a1")
        notifications.mark_read(db, world.citizen_a.id, mine.id)
        db.refresh(mine)
        first = mine.read_at
        notifications.mark_read(db, world.citizen_a.id, mine.id)
        db.refresh(mine)
        assert mine.read_at == first

    def test_marking_a_missing_one_is_false(self, db: Session, world: World) -> None:
        assert notifications.mark_read(db, world.citizen_a.id, 987654) is False

    def test_mark_all_read_touches_only_the_owners_unread_ones(
        self, db: Session, world: World
    ) -> None:
        self.note(db, world.citizen_a, "a1")
        self.note(db, world.citizen_a, "a2")
        self.note(db, world.citizen_a, "a3", read_at=datetime.now(UTC))
        self.note(db, world.citizen_b, "b1")
        assert notifications.mark_all_read(db, world.citizen_a.id) == 2
        assert notifications.unread_count(db, world.citizen_a.id) == 0
        assert notifications.unread_count(db, world.citizen_b.id) == 1
        assert notifications.mark_all_read(db, world.citizen_a.id) == 0
