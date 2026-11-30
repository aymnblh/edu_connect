"""Regression tests for multi-stack backend security, performance, and bug fixes."""
import hashlib
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, Response
from starlette.requests import Request

from app.core.middleware import RequestBodySizeLimitMiddleware
from app.core.observability import ObservabilityMiddleware, metrics
from app.models import AttendanceStatus, Class, Student, User, UserRole
from app.modules.attendance.routers import attendance as attendance_router
from app.modules.attendance.schemas import AttendanceCreate
from app.modules.schools.routers import admin_staff, admin_students
from app.modules.users.routers import users as users_router
from app.modules.users.schemas import PushTokenRequest
from app.utils.push import expected_ntfy_topic
from tests.test_access_control_boundaries import FakeDb, FakeResult, make_user, run


def test_list_staff_omits_plaintext_invite_code():
    principal = make_user("principal-1", UserRole.principal)
    invited_nurse = make_user("nurse-1", UserRole.nurse)
    invited_nurse.invite_code = "SECRET_INVITE_CODE_1234567890"
    active_teacher = make_user("teacher-1", UserRole.teacher)
    active_teacher.invite_code = None

    db = FakeDb(results=[FakeResult([invited_nurse, active_teacher])])
    items = run(admin_staff.list_staff(current_user=principal, db=db))

    assert len(items) == 2
    assert items[0].has_pending_invite is True
    assert items[1].has_pending_invite is False
    assert not hasattr(items[0], "invite_code")


def test_ntfy_topic_is_keyed_and_supports_auto_provisioning():
    user = make_user("user-123", UserRole.parent)
    topic = expected_ntfy_topic(user.id)
    unsalted_legacy = f"educonnect-{hashlib.sha256(user.id.encode()).hexdigest()[:16]}"
    assert topic != unsalted_legacy

    out = run(
        users_router.register_push_token(
            PushTokenRequest(push_token="auto"),
            current_user=user,
            db=FakeDb(),
        )
    )
    assert out == {"status": "ok", "push_token": topic}
    assert user.push_token == topic


def test_chunked_request_without_content_length_respects_body_limit():
    middleware = RequestBodySizeLimitMiddleware(app=None)
    chunks = [
        {"type": "http.request", "body": b"a" * (600 * 1024), "more_body": True},
        {"type": "http.request", "body": b"b" * (600 * 1024), "more_body": False},
    ]
    idx = 0

    async def receive():
        nonlocal idx
        msg = chunks[idx]
        idx += 1
        return msg

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/auth/login",
        "headers": [(b"content-type", b"application/json")],
        "query_string": b"",
    }
    request = Request(scope, receive=receive)

    async def read_all(req: Request):
        await req.body()
        return Response(status_code=200)

    res = run(middleware.dispatch(request, read_all))
    assert res.status_code == 413


def test_observability_normalizes_unmatched_routes():
    middleware = ObservabilityMiddleware(app=None)
    req = SimpleNamespace(
        method="GET",
        scope={},
        url=SimpleNamespace(path="/wp-login.php-random-scan-404"),
    )

    async def not_found(_req):
        return Response(status_code=404)

    before = dict(metrics._request_total)
    res = run(middleware.dispatch(req, not_found))
    assert res.status_code == 404
    assert ("GET", "__unmatched__", "4xx") in metrics._request_total
    assert ("GET", "/wp-login.php-random-scan-404", "4xx") not in metrics._request_total
    metrics._request_total.clear()
    metrics._request_total.update(before)


def test_attendance_uses_class_scoped_doc_id_and_attendance_notification(monkeypatch):
    monkeypatch.setattr(attendance_router, "create_notification", _fake_notify := _Recorder())
    teacher = make_user("teacher-1", UserRole.teacher)
    cls = Class(id="class-1", school_id="school-a", name="5A")
    student = Student(id="stu-1", school_id="school-a", full_name="Amine")
    parent = make_user("parent-1", UserRole.parent)

    async def fake_access(*_args, **_kwargs):
        return cls

    async def fake_enrolled(*_args, **_kwargs):
        return student

    monkeypatch.setattr(attendance_router, "assert_class_write_access", fake_access)
    monkeypatch.setattr(attendance_router, "assert_student_enrolled_in_class", fake_enrolled)

    saved_record = SimpleNamespace(id="class-1_stu-1_2026-11-26")
    db = FakeDb(
        results=[
            FakeResult([]),  # existing attendance
            FakeResult([parent]),  # parents
            FakeResult([saved_record]),  # reload
        ]
    )
    res = run(
        attendance_router.mark_attendance(
            class_id="class-1",
            payload=AttendanceCreate(student_id="stu-1", student_name="Amine", status=AttendanceStatus.absent, note=None),
            current_user=teacher,
            db=db,
        )
    )
    assert res is saved_record
    added_attendance = db.added[0]
    assert added_attendance.id.startswith("class-1_stu-1_")
    assert _fake_notify.calls[0]["type"] == "ATTENDANCE"


def test_import_students_rejects_invalid_utf8_with_400():
    principal = make_user("principal-1", UserRole.principal)
    bad_file = SimpleNamespace(
        filename="students.csv",
        content_type="text/csv",
        read=lambda *_args, **_kwargs: _async_val(b"\xff\xfe\x00\x80"),
    )
    with pytest.raises(HTTPException) as exc:
        run(
            admin_students.import_students(
                file=bad_file,
                current_user=principal,
                db=FakeDb(results=[FakeResult([])]),
            )
        )
    assert exc.value.status_code == 400


async def _async_val(val):
    return val


class _Recorder:
    def __init__(self):
        self.calls = []

    async def __call__(self, *_args, **kwargs):
        self.calls.append(kwargs)
        return None
