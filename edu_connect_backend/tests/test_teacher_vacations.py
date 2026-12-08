from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.models import (
    Class,
    ScheduleSlot,
    School,
    SessionCancellation,
    TeacherSessionLog,
    TeacherVacationProfile,
    User,
    UserRole,
    VacationMonthlyClosure,
)
from app.modules.vacations.calculator import (
    compute_net_with_tax,
    compute_session_amount,
    duration_minutes_between,
    rate_for_session_type,
    summarize_teacher_sessions,
)
from app.modules.vacations.routers import vacations as vac_router
from tests.test_access_control_boundaries import FakeDb, FakeResult, make_request, make_user, run


def test_vacation_decimal_calculator_and_rates():
    assert duration_minutes_between("08:30", "10:00") == 90
    assert compute_session_amount(90, Decimal("2500.00")) == Decimal("3750.00")
    assert compute_session_amount(80, Decimal("3000.00")) == Decimal("4000.00")

    profile = TeacherVacationProfile(
        school_id="school-a",
        teacher_id="t-1",
        hourly_rate_dzd=Decimal("2500.00"),
        cm_rate_dzd=Decimal("3200.00"),
        td_rate_dzd=Decimal("2200.00"),
        tp_rate_dzd=None,
        tax_rate_percent=Decimal("10.00"),
    )
    assert rate_for_session_type(profile, "CM") == Decimal("3200.00")
    assert rate_for_session_type(profile, "TD") == Decimal("2200.00")
    assert rate_for_session_type(profile, "TP") == Decimal("2500.00")  # falls back to default

    tax, net = compute_net_with_tax(Decimal("4500.00"), Decimal("10.00"))
    assert tax == Decimal("450.00")
    assert net == Decimal("4050.00")

    sessions = [
        TeacherSessionLog(duration_minutes=90, amount_dzd=Decimal("4800.00"), status="validated", attendance_linked=True),
        TeacherSessionLog(duration_minutes=60, amount_dzd=Decimal("2200.00"), status="pointed", attendance_linked=False),
        TeacherSessionLog(duration_minutes=90, amount_dzd=Decimal("3000.00"), status="rejected", attendance_linked=False),
    ]
    agg = summarize_teacher_sessions(sessions, tax_rate_percent=Decimal("10.00"))
    assert agg["validated_sessions"] == 1
    assert agg["pending_sessions"] == 1
    assert agg["rejected_sessions"] == 1
    assert agg["validated_hours"] == 1.5
    assert agg["gross_amount_dzd"] == 4800.0
    assert agg["tax_amount_dzd"] == 480.0
    assert agg["net_amount_dzd"] == 4320.0
    assert agg["estimated_net_dzd"] == 6300.0


def test_vacation_rbac_blocks_parents_and_teacher_rate_edits():
    parent = make_user("parent-1", UserRole.parent)
    teacher = make_user("teacher-1", UserRole.teacher)

    with pytest.raises(HTTPException) as exc1:
        run(vac_router.list_sessions(month="2026-12", current_user=parent, db=FakeDb()))
    assert exc1.value.status_code == 403

    with pytest.raises(HTTPException) as exc2:
        run(
            vac_router.upsert_vacation_profile(
                "teacher-1",
                vac_router.VacationProfileUpsert(contract_type="vacataire", hourly_rate_dzd=3000),
                request=make_request("/vacations/profiles/teacher-1", method="PUT"),
                current_user=teacher,
                db=FakeDb(),
            )
        )
    assert exc2.value.status_code == 403


def test_teacher_points_session_with_attendance_proof_and_auto_pricing():
    teacher = make_user("teacher-1", UserRole.teacher)
    cls = Class(id="cls-1", school_id="school-a", name="L3 Info", join_code="L3INFO")
    profile = TeacherVacationProfile(
        id="prof-1",
        school_id="school-a",
        teacher_id="teacher-1",
        contract_type="vacataire",
        hourly_rate_dzd=Decimal("2500.00"),
        cm_rate_dzd=Decimal("3000.00"),
        tax_rate_percent=Decimal("0.00"),
    )

    db = FakeDb(
        get_map={(Class, "cls-1"): cls},
        results=[
            FakeResult([]),          # _is_month_paid -> not paid
            FakeResult([profile]),   # _load_profile
            FakeResult(["att-1"]),   # _has_attendance_proof -> found!
            FakeResult(),            # record_audit_event
        ],
    )
    out = run(
        vac_router.create_session_log(
            vac_router.SessionLogCreate(
                class_id="cls-1",
                course_name="Bases de donnees",
                session_date=date(2026, 12, 3),
                start_time="08:30",
                end_time="10:00",
                session_type="CM",
                source="timetable_checkin",
            ),
            request=make_request("/vacations/sessions"),
            current_user=teacher,
            db=db,
        )
    )
    assert out.status == "pointed"
    assert out.attendance_linked is True
    assert out.duration_minutes == 90
    assert out.hourly_rate_dzd == 3000.0
    assert out.amount_dzd == 4500.0


def test_sync_month_links_attendance_respects_cancellations_and_is_idempotent(monkeypatch):
    # Fix "today" to 2026-12-10 so sync covers Dec 1..Dec 10
    monkeypatch.setattr(vac_router, "current_algeria_date", lambda: date(2026, 12, 10))
    director = make_user("dir-1", UserRole.principal)

    # Tuesday (weekday=1): Dec 1 and Dec 8 in 2026!
    # Cancel Dec 1 and reschedule makeup to Wednesday Dec 2!
    slot = ScheduleSlot(
        id="slot-1",
        school_id="school-a",
        class_id="cls-1",
        course_id="course-1",
        course_name="Analyse Numerique",
        teacher_id="t-1",
        day_of_week=1,
        start_time="09:00",
        end_time="11:00",
        created_by="dir-1",
    )
    slot.cancellations = [
        SessionCancellation(
            id="canc-1",
            school_id="school-a",
            slot_id="slot-1",
            cancelled_date="2026-12-01",
            replacement_date="2026-12-02",
            replacement_start_time="14:00",
            replacement_end_time="15:30",
            cancelled_by="t-1",
        )
    ]
    profile = TeacherVacationProfile(
        id="prof-1",
        school_id="school-a",
        teacher_id="t-1",
        contract_type="vacataire",
        hourly_rate_dzd=Decimal("2800.00"),
        cm_rate_dzd=Decimal("3000.00"),
    )

    db = FakeDb(
        results=[
            FakeResult(["t-1"]),        # active_teacher_ids
            FakeResult([profile]),      # profiles
            FakeResult([]),             # paid_teachers
            # Attendance recorded on Dec 2 (makeup!) and Dec 8 (regular Tuesday)
            FakeResult([
                ("t-1", "cls-1", datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc)),
                ("t-1", "cls-1", datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)),
            ]),
            FakeResult([]),             # lesson_rows
            FakeResult([slot]),         # slots
            FakeResult([]),             # existing session logs
            FakeResult(),               # record_audit_event
        ]
    )

    res = run(
        vac_router.sync_month_from_attendance_and_timetable(
            vac_router.SyncMonthPayload(month="2026-12", auto_validate=False),
            request=make_request("/vacations/sync-month"),
            current_user=director,
            db=db,
        )
    )
    assert res["created"] == 2
    assert res["attendance_linked"] == 2
    logs = [obj for obj in db.added if isinstance(obj, TeacherSessionLog)]
    assert len(logs) == 2
    by_date = {l.session_date: l for l in logs}
    # Dec 2 makeup: 14:00-15:30 (90 min) at default rate 2800 DA/h = 4200 DA
    assert by_date[date(2026, 12, 2)].session_type == "makeup"
    assert by_date[date(2026, 12, 2)].duration_minutes == 90
    assert by_date[date(2026, 12, 2)].amount_dzd == Decimal("4200.00")
    # Dec 8 regular CM: 09:00-11:00 (120 min) at CM rate 3000 DA/h = 6000 DA
    assert by_date[date(2026, 12, 8)].session_type == "CM"
    assert by_date[date(2026, 12, 8)].duration_minutes == 120
    assert by_date[date(2026, 12, 8)].amount_dzd == Decimal("6000.00")


def test_closure_locks_paid_month_and_exports_csv_and_pdf(monkeypatch):
    notified = []

    async def fake_notif(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(vac_router, "create_notification", fake_notif)

    director = make_user("dir-1", UserRole.principal)
    teacher = User(id="t-1", school_id="school-a", email="karim@inst.dz", full_name="Dr. Karim Mansouri", role=UserRole.teacher)
    school = School(id="school-a", name="Institut Prive El-Badr", tenant_config={"official_docs": {"school_city": "Alger"}})
    profile = TeacherVacationProfile(
        id="p-1",
        school_id="school-a",
        teacher_id="t-1",
        contract_type="vacataire",
        hourly_rate_dzd=Decimal("3000.00"),
        tax_rate_percent=Decimal("10.00"),
        bank_rib="00799999000123456789",
    )
    validated_session = TeacherSessionLog(
        id="s-1",
        school_id="school-a",
        teacher_id="t-1",
        class_id="cls-1",
        course_name="Algorithmique",
        session_date=date(2026, 12, 4),
        start_time="08:30",
        end_time="10:30",
        duration_minutes=120,
        session_type="CM",
        status="validated",
        source="attendance_sync",
        attendance_linked=True,
        hourly_rate_dzd=Decimal("3000.00"),
        amount_dzd=Decimal("6000.00"),
    )

    # 1. Close & mark paid
    db_close = FakeDb(
        get_map={(User, "t-1"): teacher},
        results=[
            FakeResult([validated_session]),
            FakeResult([profile]),
            FakeResult([]),  # no existing closure
            FakeResult(),    # record_audit_event
        ],
    )
    closure_out = run(
        vac_router.upsert_monthly_closure(
            vac_router.ClosureUpsertPayload(
                teacher_id="t-1",
                month="2026-12",
                status="paid",
                payment_reference="VIR-2026-12-09",
            ),
            request=make_request("/vacations/closures"),
            current_user=director,
            db=db_close,
        )
    )
    assert closure_out["status"] == "paid"
    assert closure_out["total_hours"] == 2.0
    assert closure_out["gross_amount_dzd"] == 6000.0
    assert closure_out["tax_amount_dzd"] == 600.0
    assert closure_out["net_amount_dzd"] == 5400.0
    assert [n["user_id"] for n in notified] == ["t-1"]

    # 2. Attempting to add a session into a paid month raises 409
    db_locked = FakeDb(results=[FakeResult(["paid"])])
    with pytest.raises(HTTPException) as exc_locked:
        run(
            vac_router.create_session_log(
                vac_router.SessionLogCreate(
                    course_name="Extra",
                    session_date=date(2026, 12, 15),
                    start_time="10:00",
                    end_time="11:00",
                ),
                request=make_request("/vacations/sessions"),
                current_user=teacher,
                db=db_locked,
            )
        )
    assert exc_locked.value.status_code == 409

    # 3. Export CSV
    stored_closure = next(obj for obj in db_close.added if isinstance(obj, VacationMonthlyClosure))
    db_csv = FakeDb(
        get_map={(School, "school-a"): school},
        results=[
            FakeResult([teacher]),
            FakeResult([profile]),
            FakeResult([validated_session]),
            FakeResult([stored_closure]),
        ],
    )
    csv_resp = run(vac_router.export_monthly_vacations_csv(month="2026-12", current_user=director, db=db_csv))
    csv_text = csv_resp.body.decode("utf-8-sig")
    assert "Dr. Karim Mansouri" in csv_text
    assert "5400,00" in csv_text
    assert "VIR-2026-12-09" in csv_text

    # 4. Download individual PDF slip
    db_pdf = FakeDb(
        get_map={(User, "t-1"): teacher, (School, "school-a"): school},
        results=[
            FakeResult([profile]),
            FakeResult([stored_closure]),
            FakeResult([validated_session]),
            FakeResult([("cls-1", "L2 Info")]),
        ],
    )
    pdf_resp = run(
        vac_router.download_teacher_vacation_slip_pdf("t-1", month="2026-12", current_user=teacher, db=db_pdf)
    )
    assert pdf_resp.media_type == "application/pdf"
    assert pdf_resp.body.startswith(b"%PDF-1.4")
