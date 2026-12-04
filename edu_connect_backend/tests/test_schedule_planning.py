import asyncio
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from app.models import (
    Class,
    Notification,
    ScheduleSlot,
    Semester,
    SessionCancellation,
    User,
    UserRole,
)
from app.modules.schedule.routers import schedule as schedule_router
from app.modules.schedule.routers.schedule import (
    ApplyYearRequest,
    CancellationCreate,
    CancellationUpdate,
    CopyTrimesterRequest,
    ExamCreate,
    SlotCreate,
    SlotUpdate,
)


def run(coro):
    return asyncio.run(coro)


def compiled_sql(statement) -> str:
    return str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )


def make_user(user_id: str, role: UserRole, school_id: str = "school-a") -> User:
    return User(
        id=user_id,
        school_id=school_id,
        email=f"{user_id}@example.test",
        full_name=user_id.replace("-", " ").title(),
        role=role,
    )


class FakeResult:
    def __init__(self, rows=None):
        self.rows = rows or []

    def scalar_one(self):
        if not self.rows:
            raise AssertionError("Expected one row")
        return self.rows[0]

    def scalar_one_or_none(self):
        return self.rows[0] if self.rows else None

    def scalars(self):
        return self

    def all(self):
        return self.rows


class FakeDb:
    def __init__(self, *, get_map=None, results=None):
        self.get_map = get_map or {}
        self.results = list(results or [])
        self.executed = []
        self.added = []
        self.deleted = []
        self.commits = 0
        self.flushes = 0
        self.refreshed = []

    async def get(self, model, key):
        return self.get_map.get((model, key))

    async def execute(self, statement, *_args, **_kwargs):
        self.executed.append(statement)
        if not self.results:
            raise AssertionError("Unexpected database query")
        return self.results.pop(0)

    def add(self, instance):
        self.added.append(instance)

    async def delete(self, instance):
        self.deleted.append(instance)

    async def flush(self):
        self.flushes += 1

    async def commit(self):
        self.commits += 1

    async def refresh(self, instance):
        if getattr(instance, "created_at", None) is None:
            instance.created_at = datetime.now(timezone.utc)
        if getattr(instance, "updated_at", None) is None:
            instance.updated_at = datetime.now(timezone.utc)
        self.refreshed.append(instance)


def make_slot(
    *,
    slot_id: str = "slot-1",
    school_id: str = "school-a",
    class_id: str = "class-a",
    teacher_id: str = "teacher-a",
    day_of_week: int = 0,
    start_time: str = "08:00",
    end_time: str = "09:00",
) -> ScheduleSlot:
    now = datetime.now(timezone.utc)
    slot = ScheduleSlot(
        id=slot_id,
        school_id=school_id,
        class_id=class_id,
        course_name="Mathematiques",
        teacher_id=teacher_id,
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
        room="Salle 101",
        color="indigo",
        created_by="principal-a",
        created_at=now,
        updated_at=now,
    )
    slot.cls = Class(id=class_id, school_id=school_id, name="1AM-A", join_code="ABC123")
    slot.teacher = make_user(teacher_id, UserRole.teacher, school_id=school_id)
    slot.semester = None
    slot.cancellations = []
    return slot


def test_slot_create_validates_color_and_semester():
    slot = SlotCreate(
        class_id="class-a",
        course_name="Mathematiques",
        teacher_id="teacher-a",
        semester_id="sem-1",
        day_of_week=6,
        start_time="08:00",
        end_time="09:30",
        color="INDIGO",
    )
    assert slot.color == "indigo"
    assert slot.semester_id == "sem-1"

    hex_slot = SlotCreate(
        class_id="class-a",
        course_name="Physique",
        teacher_id="teacher-a",
        day_of_week=0,
        start_time="09:00",
        end_time="10:00",
        color="#1A9A6B",
    )
    assert hex_slot.color == "#1a9a6b"

    with pytest.raises(ValidationError):
        SlotCreate(
            class_id="class-a",
            course_name="Mathematiques",
            teacher_id="teacher-a",
            day_of_week=0,
            start_time="08:00",
            end_time="09:00",
            color="neon-rainbow",
        )


def test_cancellation_create_validates_replacement_fields():
    valid = CancellationCreate(
        cancelled_date="2026-12-01",
        reason="Formation",
        replacement_date="2026-12-03",
        replacement_start_time="10:00",
        replacement_end_time="11:30",
        replacement_room="Salle 202",
    )
    assert valid.replacement_date == "2026-12-03"
    assert valid.replacement_room == "Salle 202"

    # Replacement time without replacement_date must fail
    with pytest.raises(ValidationError):
        CancellationCreate(
            cancelled_date="2026-12-01",
            replacement_start_time="10:00",
        )

    # End before start must fail
    with pytest.raises(ValidationError):
        CancellationCreate(
            cancelled_date="2026-12-01",
            replacement_date="2026-12-03",
            replacement_start_time="12:00",
            replacement_end_time="11:00",
        )


def test_cancel_session_with_replacement_notifies_parents_and_admins():
    slot = make_slot()
    teacher = make_user("teacher-a", UserRole.teacher)
    parent = make_user("parent-a", UserRole.parent)
    principal = make_user("principal-a", UserRole.principal)

    db = FakeDb(
        results=[
            FakeResult([slot]),      # _load_slot
            FakeResult([]),          # existing cancellation check
            FakeResult([parent]),    # _notify_class_parents: parents query
            FakeResult([parent]),    # create_notification(parent): user lookup
            FakeResult([]),          # create_notification(parent): preference check
            FakeResult([principal]), # _notify_school_admins: admins query
            FakeResult([principal]), # create_notification(principal): user lookup
            FakeResult([]),          # create_notification(principal): preference check
        ]
    )

    out = run(
        schedule_router.cancel_session(
            slot.id,
            CancellationCreate(
                cancelled_date="2026-12-07",
                reason="Conge maladie",
                replacement_date="2026-12-09",
            ),
            current_user=teacher,
            db=db,
        )
    )

    assert out.cancelled_date == "2026-12-07"
    assert out.replacement_date == "2026-12-09"
    # Defaults to slot start/end/room when omitted
    assert out.replacement_start_time == "08:00"
    assert out.replacement_end_time == "09:00"
    assert out.replacement_room == "Salle 101"

    added_notifs = [item for item in db.added if isinstance(item, Notification)]
    assert len(added_notifs) == 2
    assert {n.user_id for n in added_notifs} == {"parent-a", "principal-a"}
    assert all("09/12/2026" in n.content for n in added_notifs)


def test_cancel_session_rejects_identical_replacement_date_and_time():
    slot = make_slot(start_time="08:00", end_time="09:00")
    teacher = make_user("teacher-a", UserRole.teacher)
    db = FakeDb(
        results=[
            FakeResult([slot]),
            FakeResult([]),
        ]
    )

    with pytest.raises(HTTPException) as exc:
        run(
            schedule_router.cancel_session(
                slot.id,
                CancellationCreate(
                    cancelled_date="2026-12-07",
                    replacement_date="2026-12-07",
                    replacement_start_time="08:00",
                    replacement_end_time="09:00",
                ),
                current_user=teacher,
                db=db,
            )
        )
    assert exc.value.status_code == 422


def test_update_and_delete_cancellation_enforce_ownership():
    slot = make_slot(teacher_id="teacher-a")
    other_teacher = make_user("teacher-b", UserRole.teacher)
    owning_teacher = make_user("teacher-a", UserRole.teacher)
    existing = SessionCancellation(
        id="cancel-1",
        school_id="school-a",
        slot_id=slot.id,
        cancelled_date="2026-12-07",
        reason="Absent",
        cancelled_by="teacher-a",
        created_at=datetime.now(timezone.utc),
    )

    # Another teacher cannot update
    with pytest.raises(HTTPException) as exc:
        run(
            schedule_router.update_cancellation(
                slot.id,
                "cancel-1",
                CancellationUpdate(replacement_date="2026-12-10"),
                current_user=other_teacher,
                db=FakeDb(results=[FakeResult([slot])]),
            )
        )
    assert exc.value.status_code == 403

    # Owning teacher can update to add replacement
    db_update = FakeDb(
        results=[
            FakeResult([slot]),
            FakeResult([existing]),
            FakeResult([]),  # parents
            FakeResult([]),  # admins
        ]
    )
    updated = run(
        schedule_router.update_cancellation(
            slot.id,
            "cancel-1",
            CancellationUpdate(
                replacement_date="2026-12-10",
                replacement_start_time="14:00",
                replacement_end_time="15:00",
            ),
            current_user=owning_teacher,
            db=db_update,
        )
    )
    assert updated.replacement_date == "2026-12-10"
    assert updated.replacement_start_time == "14:00"

    # Owning teacher can delete/restore
    db_delete = FakeDb(
        results=[
            FakeResult([slot]),
            FakeResult([existing]),
            FakeResult([]),  # parents
            FakeResult([]),  # admins
        ]
    )
    res = run(
        schedule_router.delete_cancellation(
            slot.id,
            "cancel-1",
            current_user=owning_teacher,
            db=db_delete,
        )
    )
    assert res["status"] == "success"
    assert existing in db_delete.deleted


def test_get_my_teacher_schedule_filters_by_teacher_and_school():
    teacher = make_user("teacher-a", UserRole.teacher)
    parent = make_user("parent-a", UserRole.parent)

    with pytest.raises(HTTPException) as exc:
        run(
            schedule_router.get_my_teacher_schedule(
                current_user=parent,
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    slot = make_slot(teacher_id="teacher-a")
    db = FakeDb(results=[FakeResult([slot])])
    slots = run(
        schedule_router.get_my_teacher_schedule(
            semester_id="sem-1",
            current_user=teacher,
            db=db,
        )
    )
    assert len(slots) == 1
    assert slots[0].class_name == "1AM-A"
    sql = compiled_sql(db.executed[0])
    assert "schedule_slots.school_id = 'school-a'" in sql
    assert "schedule_slots.teacher_id = 'teacher-a'" in sql


def test_copy_trimester_schedule_clones_non_duplicate_slots():
    principal = make_user("principal-a", UserRole.principal)
    teacher = make_user("teacher-a", UserRole.teacher)

    with pytest.raises(HTTPException) as exc:
        run(
            schedule_router.copy_trimester_schedule(
                "class-a",
                CopyTrimesterRequest(target_semester_id="sem-2"),
                current_user=teacher,
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    cls = Class(id="class-a", school_id="school-a", name="1AM-A", join_code="ABC123")
    sem1 = Semester(
        id="sem-1",
        school_id="school-a",
        name="Trimester 1",
        start_date=datetime(2026, 9, 15, tzinfo=timezone.utc),
        end_date=datetime(2026, 12, 15, tzinfo=timezone.utc),
        is_active=True,
    )
    sem2 = Semester(
        id="sem-2",
        school_id="school-a",
        name="Trimester 2",
        start_date=datetime(2027, 1, 5, tzinfo=timezone.utc),
        end_date=datetime(2027, 3, 25, tzinfo=timezone.utc),
        is_active=False,
    )
    src_slot_1 = make_slot(slot_id="s1", day_of_week=0, start_time="08:00", end_time="09:00")
    src_slot_2 = make_slot(slot_id="s2", day_of_week=1, start_time="10:00", end_time="11:00")
    existing_target_slot = make_slot(slot_id="t1", day_of_week=0, start_time="08:00", end_time="09:00")
    cloned_slot = make_slot(slot_id="s2-clone", day_of_week=1, start_time="10:00", end_time="11:00")
    cloned_slot.semester_id = "sem-2"
    cloned_slot.semester = sem2

    db = FakeDb(
        results=[
            FakeResult([cls]),                  # class lookup
            FakeResult([sem2]),                 # target semester verify
            FakeResult([sem1]),                 # source semester verify
            FakeResult([src_slot_1, src_slot_2]),  # source slots
            FakeResult([existing_target_slot]),    # existing target slots (s1 already exists)
            FakeResult([cloned_slot]),          # _load_slot for newly created clone
        ]
    )

    result = run(
        schedule_router.copy_trimester_schedule(
            "class-a",
            CopyTrimesterRequest(source_semester_id="sem-1", target_semester_id="sem-2"),
            current_user=principal,
            db=db,
        )
    )
    assert result.copied == 1
    assert len(result.slots) == 1
    assert result.slots[0].semester_id == "sem-2"


def test_parent_cannot_modify_any_schedule_or_cancellation():
    parent = make_user("parent-a", UserRole.parent)
    slot = make_slot()
    cls = Class(id="class-a", school_id="school-a", name="1AM-A", join_code="ABC123")

    calls = [
        schedule_router.create_slot(
            SlotCreate(
                class_id="class-a",
                course_name="Mathematiques",
                teacher_id="teacher-a",
                day_of_week=0,
                start_time="08:00",
                end_time="09:00",
            ),
            current_user=parent,
            db=FakeDb(),
        ),
        schedule_router.update_slot(
            slot.id,
            SlotUpdate(room="Salle 999"),
            current_user=parent,
            db=FakeDb(),
        ),
        schedule_router.delete_slot(
            slot.id,
            current_user=parent,
            db=FakeDb(),
        ),
        schedule_router.copy_trimester_schedule(
            "class-a",
            CopyTrimesterRequest(target_semester_id="sem-2"),
            current_user=parent,
            db=FakeDb(),
        ),
        schedule_router.cancel_session(
            slot.id,
            CancellationCreate(cancelled_date="2026-12-07", replacement_date="2026-12-09"),
            current_user=parent,
            db=FakeDb(results=[FakeResult([slot])]),
        ),
        schedule_router.update_cancellation(
            slot.id,
            "cancel-1",
            CancellationUpdate(reason="Blocked"),
            current_user=parent,
            db=FakeDb(results=[FakeResult([slot])]),
        ),
        schedule_router.delete_cancellation(
            slot.id,
            "cancel-1",
            current_user=parent,
            db=FakeDb(results=[FakeResult([slot])]),
        ),
        schedule_router.create_exam(
            ExamCreate(
                class_id="class-a",
                course_name="Mathematiques",
                exam_date="2026-12-10",
                start_time="08:00",
                end_time="10:00",
            ),
            current_user=parent,
            db=FakeDb(get_map={(Class, "class-a"): cls}),
        ),
    ]

    for coro in calls:
        with pytest.raises(HTTPException) as exc:
            run(coro)
        assert exc.value.status_code == 403


def test_apply_schedule_to_full_year_promotes_and_deduplicates():
    principal = make_user("principal-a", UserRole.principal)
    teacher = make_user("teacher-a", UserRole.teacher)

    with pytest.raises(HTTPException) as exc:
        run(
            schedule_router.apply_schedule_to_full_year(
                "class-a",
                ApplyYearRequest(source_semester_id="sem-1"),
                current_user=teacher,
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    cls = Class(id="class-a", school_id="school-a", name="1AM-A", join_code="ABC123")
    sem1 = Semester(
        id="sem-1",
        school_id="school-a",
        name="Trimester 1",
        start_date=datetime(2026, 9, 15, tzinfo=timezone.utc),
        end_date=datetime(2026, 12, 15, tzinfo=timezone.utc),
        is_active=True,
    )
    src_dup = make_slot(slot_id="s-dup", day_of_week=0, start_time="08:00", end_time="09:00")
    src_dup.semester_id = "sem-1"
    src_new = make_slot(slot_id="s-new", day_of_week=1, start_time="10:00", end_time="11:00")
    src_new.semester_id = "sem-1"
    existing_year = make_slot(slot_id="y-1", day_of_week=0, start_time="08:00", end_time="09:00")
    existing_year.semester_id = None
    reloaded = make_slot(slot_id="s-new", day_of_week=1, start_time="10:00", end_time="11:00")
    reloaded.semester_id = None

    db = FakeDb(
        results=[
            FakeResult([cls]),
            FakeResult([sem1]),
            FakeResult([src_dup, src_new]),
            FakeResult([existing_year]),
            FakeResult([reloaded]),
        ]
    )

    out = run(
        schedule_router.apply_schedule_to_full_year(
            "class-a",
            ApplyYearRequest(source_semester_id="sem-1"),
            current_user=principal,
            db=db,
        )
    )
    assert out.updated == 1
    assert out.removed_duplicates == 1
    assert src_new.semester_id is None
    assert src_dup in db.deleted
    assert len(out.slots) == 1
    assert out.slots[0].semester_id is None


def test_copy_trimester_schedule_supports_all_trimesters():
    principal = make_user("principal-a", UserRole.principal)
    cls = Class(id="class-a", school_id="school-a", name="1AM-A", join_code="ABC123")
    sem1 = Semester(
        id="sem-1",
        school_id="school-a",
        name="Trimester 1",
        start_date=datetime(2026, 9, 15, tzinfo=timezone.utc),
        end_date=datetime(2026, 12, 15, tzinfo=timezone.utc),
        is_active=True,
    )
    sem2 = Semester(
        id="sem-2",
        school_id="school-a",
        name="Trimester 2",
        start_date=datetime(2027, 1, 5, tzinfo=timezone.utc),
        end_date=datetime(2027, 3, 25, tzinfo=timezone.utc),
        is_active=False,
    )
    sem3 = Semester(
        id="sem-3",
        school_id="school-a",
        name="Trimester 3",
        start_date=datetime(2027, 4, 10, tzinfo=timezone.utc),
        end_date=datetime(2027, 6, 25, tzinfo=timezone.utc),
        is_active=False,
    )
    src_slot = make_slot(slot_id="s1", day_of_week=0, start_time="08:00", end_time="09:00")
    clone2 = make_slot(slot_id="c2", day_of_week=0, start_time="08:00", end_time="09:00")
    clone2.semester_id = "sem-2"
    clone3 = make_slot(slot_id="c3", day_of_week=0, start_time="08:00", end_time="09:00")
    clone3.semester_id = "sem-3"

    db = FakeDb(
        results=[
            FakeResult([cls]),               # class lookup
            FakeResult([sem1, sem2, sem3]),  # all school semesters
            FakeResult([sem1]),              # verify source semester
            FakeResult([src_slot]),          # source slots
            FakeResult([]),                  # existing in sem-2
            FakeResult([]),                  # existing in sem-3
            FakeResult([clone2]),            # _load_slot for sem-2 clone
            FakeResult([clone3]),            # _load_slot for sem-3 clone
        ]
    )

    out = run(
        schedule_router.copy_trimester_schedule(
            "class-a",
            CopyTrimesterRequest(source_semester_id="sem-1", target_all_trimesters=True),
            current_user=principal,
            db=db,
        )
    )
    assert out.copied == 2
    assert {slot.semester_id for slot in out.slots} == {"sem-2", "sem-3"}


def test_get_my_teacher_schedule_scope_year_filters_null_semester():
    teacher = make_user("teacher-a", UserRole.teacher)
    slot = make_slot(teacher_id="teacher-a")
    db = FakeDb(results=[FakeResult([slot])])
    out = run(
        schedule_router.get_my_teacher_schedule(
            scope="year",
            current_user=teacher,
            db=db,
        )
    )
    assert len(out) == 1
    sql = compiled_sql(db.executed[0])
    assert "schedule_slots.semester_id IS NULL" in sql


