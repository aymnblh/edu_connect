"""Teacher Vacations Router: automatic hours x hourly rate (DA) calculation linked to pointed sessions.

Designed for Algerian private higher education & institutes where most teachers are vacataires:
- Configure per-teacher contract type (vacataire/permanent), hourly rate (DA/h),
  optional CM/TD/TP differentiated rates, optional IRG %, and RIB/CCP.
- Teachers point their daily sessions in 1 click (linked to timetable & verified against student attendance).
- Direction can auto-sync an entire month's sessions directly from Attendance + LessonEntry + ScheduleSlot,
  validate in 1 click, approve/mark paid, export CSV for accounting, and download individual PDF vacation slips.
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_event
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import (
    Attendance,
    Class,
    LessonEntry,
    ScheduleSlot,
    School,
    User,
    UserRole,
)
from app.modules.documents.qr_pdf import render_vacation_slip_pdf
from app.modules.finance.fees import dec, format_da, money
from app.modules.schools.calendar import ALGERIA_TZ
from app.modules.vacations.calculator import (
    compute_net_with_tax,
    compute_session_amount,
    current_algeria_date,
    current_algeria_month,
    duration_minutes_between,
    iter_dates_between,
    minutes_to_hours,
    month_bounds,
    rate_for_session_type,
    summarize_teacher_sessions,
)
from app.modules.vacations.models import (
    TeacherSessionLog,
    TeacherVacationProfile,
    VacationMonthlyClosure,
)
from app.utils.notifications import create_notification

router = APIRouter(prefix="/vacations", tags=["Teacher Vacations"])

ADMIN_ROLES = {UserRole.principal, UserRole.secretary}
ContractType = Literal["vacataire", "permanent"]
SessionType = Literal["CM", "TD", "TP", "exam", "makeup"]
SessionStatus = Literal["pointed", "validated", "rejected"]


def _clean_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


def _require_admin(user: User) -> str:
    if user.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")
    if not user.school_id:
        raise HTTPException(status_code=400, detail="Utilisateur non assigne a un etablissement.")
    return user.school_id


def _require_staff_or_teacher(user: User) -> str:
    if user.role not in ADMIN_ROLES | {UserRole.teacher}:
        raise HTTPException(status_code=403, detail="Acces non autorise a la gestion des vacations.")
    if not user.school_id:
        raise HTTPException(status_code=400, detail="Utilisateur non assigne a un etablissement.")
    return user.school_id


def _safe_month(month: Optional[str]) -> tuple[str, date, date]:
    resolved = (month or current_algeria_month()).strip()
    try:
        start, end_excl = month_bounds(resolved)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return resolved, start, end_excl


async def _is_month_paid(db: AsyncSession, school_id: str, teacher_id: str, month: str) -> bool:
    closure = (
        await db.execute(
            select(VacationMonthlyClosure.status).where(
                VacationMonthlyClosure.school_id == school_id,
                VacationMonthlyClosure.teacher_id == teacher_id,
                VacationMonthlyClosure.month == month,
            )
        )
    ).scalar_one_or_none()
    return closure == "paid"


async def _has_attendance_proof(
    db: AsyncSession,
    *,
    school_id: str,
    teacher_id: str,
    class_id: Optional[str],
    session_date: date,
) -> bool:
    if not class_id:
        return False
    day_start = datetime.combine(session_date, time.min, tzinfo=timezone.utc)
    day_end = datetime.combine(session_date, time.max, tzinfo=timezone.utc)
    row = (
        await db.execute(
            select(Attendance.id)
            .where(
                Attendance.school_id == school_id,
                Attendance.class_id == class_id,
                Attendance.recorded_by == teacher_id,
                Attendance.date >= day_start,
                Attendance.date <= day_end,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    return row is not None


async def _load_profile(db: AsyncSession, school_id: str, teacher_id: str) -> Optional[TeacherVacationProfile]:
    return (
        await db.execute(
            select(TeacherVacationProfile).where(
                TeacherVacationProfile.school_id == school_id,
                TeacherVacationProfile.teacher_id == teacher_id,
            )
        )
    ).scalar_one_or_none()


# ── Pydantic Schemas ─────────────────────────────────────────────────────────


class VacationProfileUpsert(BaseModel):
    contract_type: ContractType = "vacataire"
    hourly_rate_dzd: float = Field(ge=0, le=500_000)
    cm_rate_dzd: Optional[float] = Field(default=None, ge=0, le=500_000)
    td_rate_dzd: Optional[float] = Field(default=None, ge=0, le=500_000)
    tp_rate_dzd: Optional[float] = Field(default=None, ge=0, le=500_000)
    tax_rate_percent: float = Field(default=0, ge=0, le=50)
    bank_rib: Optional[str] = Field(default=None, max_length=64)
    notes: Optional[str] = Field(default=None, max_length=1000)


class VacationProfileOut(BaseModel):
    teacher_id: str
    teacher_name: str
    teacher_email: str
    contract_type: str
    hourly_rate_dzd: float
    cm_rate_dzd: Optional[float] = None
    td_rate_dzd: Optional[float] = None
    tp_rate_dzd: Optional[float] = None
    tax_rate_percent: float
    bank_rib: Optional[str] = None
    notes: Optional[str] = None
    configured: bool


class SessionLogCreate(BaseModel):
    teacher_id: Optional[str] = Field(default=None, max_length=128)
    class_id: Optional[str] = Field(default=None, max_length=36)
    course_id: Optional[str] = Field(default=None, max_length=36)
    schedule_slot_id: Optional[str] = Field(default=None, max_length=36)
    course_name: str = Field(min_length=1, max_length=255)
    session_date: date
    start_time: str = Field(min_length=5, max_length=5)
    end_time: str = Field(min_length=5, max_length=5)
    session_type: SessionType = "CM"
    source: Literal["manual", "timetable_checkin", "admin"] = "manual"
    hourly_rate_dzd: Optional[float] = Field(default=None, ge=0, le=500_000)
    auto_validate: bool = False
    notes: Optional[str] = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_times(self):
        duration_minutes_between(self.start_time, self.end_time)
        return self


class SessionLogUpdate(BaseModel):
    course_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    session_date: Optional[date] = None
    start_time: Optional[str] = Field(default=None, min_length=5, max_length=5)
    end_time: Optional[str] = Field(default=None, min_length=5, max_length=5)
    session_type: Optional[SessionType] = None
    hourly_rate_dzd: Optional[float] = Field(default=None, ge=0, le=500_000)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SessionRejectPayload(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


class BulkValidatePayload(BaseModel):
    month: Optional[str] = None
    teacher_id: Optional[str] = None


class SyncMonthPayload(BaseModel):
    month: Optional[str] = None
    auto_validate: bool = False


class ClosureUpsertPayload(BaseModel):
    teacher_id: str = Field(min_length=1, max_length=128)
    month: str = Field(min_length=7, max_length=7)
    status: Literal["approved", "paid"] = "approved"
    payment_reference: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SessionLogOut(BaseModel):
    id: str
    teacher_id: str
    teacher_name: str
    class_id: Optional[str] = None
    class_name: Optional[str] = None
    course_id: Optional[str] = None
    schedule_slot_id: Optional[str] = None
    course_name: str
    session_date: date
    start_time: str
    end_time: str
    duration_minutes: int
    duration_hours: float
    session_type: str
    status: str
    source: str
    attendance_linked: bool
    hourly_rate_dzd: float
    amount_dzd: float
    notes: Optional[str] = None
    rejection_reason: Optional[str] = None
    validated_at: Optional[datetime] = None
    created_at: datetime


def _profile_out(teacher: User, profile: Optional[TeacherVacationProfile]) -> VacationProfileOut:
    if profile is None:
        return VacationProfileOut(
            teacher_id=teacher.id,
            teacher_name=teacher.full_name,
            teacher_email=teacher.email,
            contract_type="vacataire",
            hourly_rate_dzd=0.0,
            cm_rate_dzd=None,
            td_rate_dzd=None,
            tp_rate_dzd=None,
            tax_rate_percent=0.0,
            bank_rib=None,
            notes=None,
            configured=False,
        )
    return VacationProfileOut(
        teacher_id=teacher.id,
        teacher_name=teacher.full_name,
        teacher_email=teacher.email,
        contract_type=profile.contract_type,
        hourly_rate_dzd=money(profile.hourly_rate_dzd),
        cm_rate_dzd=money(profile.cm_rate_dzd) if profile.cm_rate_dzd is not None else None,
        td_rate_dzd=money(profile.td_rate_dzd) if profile.td_rate_dzd is not None else None,
        tp_rate_dzd=money(profile.tp_rate_dzd) if profile.tp_rate_dzd is not None else None,
        tax_rate_percent=money(profile.tax_rate_percent),
        bank_rib=profile.bank_rib,
        notes=profile.notes,
        configured=True,
    )


def _session_out(
    session: TeacherSessionLog,
    *,
    teacher_map: dict[str, str],
    class_map: dict[str, str],
) -> SessionLogOut:
    return SessionLogOut(
        id=session.id,
        teacher_id=session.teacher_id,
        teacher_name=teacher_map.get(session.teacher_id, ""),
        class_id=session.class_id,
        class_name=class_map.get(session.class_id or "") if session.class_id else None,
        course_id=session.course_id,
        schedule_slot_id=session.schedule_slot_id,
        course_name=session.course_name,
        session_date=session.session_date,
        start_time=session.start_time,
        end_time=session.end_time,
        duration_minutes=session.duration_minutes,
        duration_hours=minutes_to_hours(session.duration_minutes),
        session_type=session.session_type,
        status=session.status,
        source=session.source,
        attendance_linked=bool(session.attendance_linked),
        hourly_rate_dzd=money(session.hourly_rate_dzd),
        amount_dzd=money(session.amount_dzd),
        notes=session.notes,
        rejection_reason=session.rejection_reason,
        validated_at=session.validated_at,
        created_at=session.created_at,
    )


# ── Teacher Vacation Profiles (Hourly Rates in DA) ───────────────────────────


@router.get("/profiles", response_model=list[VacationProfileOut])
async def list_vacation_profiles(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_staff_or_teacher(current_user)
    teacher_stmt = select(User).where(
        User.school_id == school_id,
        User.role == UserRole.teacher,
        User.deactivated_at.is_(None),
    )
    if current_user.role == UserRole.teacher:
        teacher_stmt = teacher_stmt.where(User.id == current_user.id)
    teachers = (await db.execute(teacher_stmt.order_by(User.full_name.asc()))).scalars().all()
    if not teachers:
        return []

    prof_stmt = select(TeacherVacationProfile).where(TeacherVacationProfile.school_id == school_id)
    if current_user.role == UserRole.teacher:
        prof_stmt = prof_stmt.where(TeacherVacationProfile.teacher_id == current_user.id)
    profiles = {p.teacher_id: p for p in (await db.execute(prof_stmt)).scalars().all()}

    return [_profile_out(t, profiles.get(t.id)) for t in teachers]


@router.put("/profiles/{teacher_id}", response_model=VacationProfileOut)
async def upsert_vacation_profile(
    teacher_id: str,
    payload: VacationProfileUpsert,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    teacher = await db.get(User, teacher_id)
    if teacher is None or teacher.school_id != school_id or teacher.role != UserRole.teacher:
        raise HTTPException(status_code=404, detail="Enseignant introuvable.")

    now = datetime.now(timezone.utc)
    profile = await _load_profile(db, school_id, teacher_id)
    if profile is None:
        profile = TeacherVacationProfile(
            id=str(uuid.uuid4()),
            school_id=school_id,
            teacher_id=teacher_id,
            created_at=now,
        )
        db.add(profile)

    profile.contract_type = payload.contract_type
    profile.hourly_rate_dzd = dec(payload.hourly_rate_dzd)
    profile.cm_rate_dzd = dec(payload.cm_rate_dzd) if payload.cm_rate_dzd is not None else None
    profile.td_rate_dzd = dec(payload.td_rate_dzd) if payload.td_rate_dzd is not None else None
    profile.tp_rate_dzd = dec(payload.tp_rate_dzd) if payload.tp_rate_dzd is not None else None
    profile.tax_rate_percent = dec(payload.tax_rate_percent)
    profile.bank_rib = _clean_optional(payload.bank_rib)
    profile.notes = _clean_optional(payload.notes)
    profile.updated_by = current_user.id
    profile.updated_at = now

    await record_audit_event(
        db,
        action="vacations.profile_updated",
        actor=current_user,
        school_id=school_id,
        resource_type="teacher_vacation_profile",
        resource_id=teacher_id,
        method=request.method,
        path=request.url.path,
        metadata={
            "contract_type": payload.contract_type,
            "hourly_rate_dzd": money(profile.hourly_rate_dzd),
            "tax_rate_percent": money(profile.tax_rate_percent),
        },
    )
    await db.commit()
    return _profile_out(teacher, profile)


# ── Teacher Today's Sessions (1-click check-in) ──────────────────────────────


@router.get("/my-today")
async def get_my_today_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return today's scheduled sessions for the logged-in teacher, with attendance & pointage state."""
    if current_user.role != UserRole.teacher or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve aux enseignants.")
    school_id = current_user.school_id
    today = current_algeria_date()
    today_iso = today.isoformat()
    today_dow = today.weekday()

    slots = (
        await db.execute(
            select(ScheduleSlot)
            .options(selectinload(ScheduleSlot.cancellations), selectinload(ScheduleSlot.cls))
            .where(ScheduleSlot.school_id == school_id, ScheduleSlot.teacher_id == current_user.id)
        )
    ).scalars().all()

    profile = await _load_profile(db, school_id, current_user.id)
    existing_logs = (
        await db.execute(
            select(TeacherSessionLog).where(
                TeacherSessionLog.school_id == school_id,
                TeacherSessionLog.teacher_id == current_user.id,
                TeacherSessionLog.session_date == today,
            )
        )
    ).scalars().all()
    logs_by_key = {(l.schedule_slot_id, l.start_time): l for l in existing_logs}
    logs_by_class_start = {(l.class_id, l.start_time): l for l in existing_logs}

    day_start = datetime.combine(today, time.min, tzinfo=timezone.utc)
    day_end = datetime.combine(today, time.max, tzinfo=timezone.utc)
    attended_class_ids = set(
        (
            await db.execute(
                select(Attendance.class_id)
                .where(
                    Attendance.school_id == school_id,
                    Attendance.recorded_by == current_user.id,
                    Attendance.date >= day_start,
                    Attendance.date <= day_end,
                )
                .distinct()
            )
        ).scalars().all()
    )

    items = []
    for slot in slots:
        cancellations = slot.cancellations or []
        cancelled_today = any(c.cancelled_date == today_iso for c in cancellations)
        if slot.day_of_week == today_dow and not cancelled_today:
            dur = duration_minutes_between(slot.start_time, slot.end_time)
            rate = rate_for_session_type(profile, "CM")
            existing = logs_by_key.get((slot.id, slot.start_time)) or logs_by_class_start.get((slot.class_id, slot.start_time))
            items.append(
                {
                    "schedule_slot_id": slot.id,
                    "class_id": slot.class_id,
                    "class_name": slot.cls.name if slot.cls else None,
                    "course_id": slot.course_id,
                    "course_name": slot.course_name,
                    "session_date": today_iso,
                    "start_time": slot.start_time,
                    "end_time": slot.end_time,
                    "duration_minutes": dur,
                    "duration_hours": minutes_to_hours(dur),
                    "session_type": "CM",
                    "room": slot.room,
                    "attendance_recorded_today": slot.class_id in attended_class_ids,
                    "already_pointed": existing is not None,
                    "session_log_id": existing.id if existing else None,
                    "session_status": existing.status if existing else None,
                    "estimated_rate_dzd": money(rate),
                    "estimated_amount_dzd": money(compute_session_amount(dur, rate)),
                }
            )
        for c in cancellations:
            if c.replacement_date == today_iso:
                st = c.replacement_start_time or slot.start_time
                et = c.replacement_end_time or slot.end_time
                dur = duration_minutes_between(st, et)
                rate = rate_for_session_type(profile, "makeup")
                existing = logs_by_key.get((slot.id, st)) or logs_by_class_start.get((slot.class_id, st))
                items.append(
                    {
                        "schedule_slot_id": slot.id,
                        "class_id": slot.class_id,
                        "class_name": slot.cls.name if slot.cls else None,
                        "course_id": slot.course_id,
                        "course_name": slot.course_name,
                        "session_date": today_iso,
                        "start_time": st,
                        "end_time": et,
                        "duration_minutes": dur,
                        "duration_hours": minutes_to_hours(dur),
                        "session_type": "makeup",
                        "room": c.replacement_room or slot.room,
                        "attendance_recorded_today": slot.class_id in attended_class_ids,
                        "already_pointed": existing is not None,
                        "session_log_id": existing.id if existing else None,
                        "session_status": existing.status if existing else None,
                        "estimated_rate_dzd": money(rate),
                        "estimated_amount_dzd": money(compute_session_amount(dur, rate)),
                    }
                )

    items.sort(key=lambda x: x["start_time"])
    return {
        "date": today_iso,
        "profile": _profile_out(current_user, profile),
        "sessions": items,
    }


# ── Session Logs CRUD & Validation ───────────────────────────────────────────


@router.get("/sessions", response_model=list[SessionLogOut])
async def list_sessions(
    month: Optional[str] = Query(default=None),
    teacher_id: Optional[str] = Query(default=None),
    status_filter: Optional[SessionStatus] = Query(default=None, alias="status"),
    session_type: Optional[SessionType] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_staff_or_teacher(current_user)
    _, start_day, end_excl = _safe_month(month)

    stmt = select(TeacherSessionLog).where(
        TeacherSessionLog.school_id == school_id,
        TeacherSessionLog.session_date >= start_day,
        TeacherSessionLog.session_date < end_excl,
    )
    if current_user.role == UserRole.teacher:
        stmt = stmt.where(TeacherSessionLog.teacher_id == current_user.id)
    elif teacher_id:
        stmt = stmt.where(TeacherSessionLog.teacher_id == teacher_id)

    if status_filter:
        stmt = stmt.where(TeacherSessionLog.status == status_filter)
    if session_type:
        stmt = stmt.where(TeacherSessionLog.session_type == session_type)

    rows = (
        await db.execute(
            stmt.order_by(TeacherSessionLog.session_date.desc(), TeacherSessionLog.start_time.desc()).limit(1000)
        )
    ).scalars().all()
    if not rows:
        return []

    t_ids = list({r.teacher_id for r in rows})
    c_ids = list({r.class_id for r in rows if r.class_id})
    teacher_map = dict(
        (await db.execute(select(User.id, User.full_name).where(User.school_id == school_id, User.id.in_(t_ids)))).all()
    )
    class_map: dict[str, str] = {}
    if c_ids:
        class_map = dict(
            (await db.execute(select(Class.id, Class.name).where(Class.school_id == school_id, Class.id.in_(c_ids)))).all()
        )
    return [_session_out(r, teacher_map=teacher_map, class_map=class_map) for r in rows]


@router.post("/sessions", response_model=SessionLogOut, status_code=status.HTTP_201_CREATED)
async def create_session_log(
    payload: SessionLogCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Point a teaching session (teacher self-check-in or admin entry) and auto-compute DA amount."""
    school_id = _require_staff_or_teacher(current_user)
    is_admin = current_user.role in ADMIN_ROLES

    if is_admin:
        if not payload.teacher_id:
            raise HTTPException(status_code=400, detail="Selectionnez un enseignant.")
        target_teacher = await db.get(User, payload.teacher_id)
        if target_teacher is None or target_teacher.school_id != school_id or target_teacher.role != UserRole.teacher:
            raise HTTPException(status_code=404, detail="Enseignant introuvable.")
    else:
        target_teacher = current_user

    month_str = payload.session_date.strftime("%Y-%m")
    if await _is_month_paid(db, school_id, target_teacher.id, month_str):
        raise HTTPException(status_code=409, detail="Ce mois de vacation est deja cloture et paye.")

    class_name = None
    if payload.class_id:
        cls = await db.get(Class, payload.class_id)
        if cls is None or cls.school_id != school_id:
            raise HTTPException(status_code=404, detail="Classe introuvable.")
        class_name = cls.name

    duration_minutes = duration_minutes_between(payload.start_time, payload.end_time)
    profile = await _load_profile(db, school_id, target_teacher.id)
    if is_admin and payload.hourly_rate_dzd is not None:
        hourly_rate = dec(payload.hourly_rate_dzd)
    else:
        hourly_rate = rate_for_session_type(profile, payload.session_type)
    amount_dzd = compute_session_amount(duration_minutes, hourly_rate)

    attendance_linked = await _has_attendance_proof(
        db,
        school_id=school_id,
        teacher_id=target_teacher.id,
        class_id=payload.class_id,
        session_date=payload.session_date,
    )

    now = datetime.now(timezone.utc)
    auto_val = bool(is_admin and payload.auto_validate)
    session = TeacherSessionLog(
        id=str(uuid.uuid4()),
        school_id=school_id,
        teacher_id=target_teacher.id,
        class_id=payload.class_id,
        course_id=payload.course_id,
        schedule_slot_id=payload.schedule_slot_id,
        course_name=payload.course_name.strip(),
        session_date=payload.session_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        duration_minutes=duration_minutes,
        session_type=payload.session_type,
        status="validated" if auto_val else "pointed",
        source="admin" if is_admin else payload.source,
        attendance_linked=attendance_linked,
        hourly_rate_dzd=hourly_rate,
        amount_dzd=amount_dzd,
        notes=_clean_optional(payload.notes),
        recorded_by=current_user.id,
        validated_by=current_user.id if auto_val else None,
        validated_at=now if auto_val else None,
        created_at=now,
        updated_at=now,
    )
    db.add(session)

    await record_audit_event(
        db,
        action="vacations.session_recorded",
        actor=current_user,
        school_id=school_id,
        resource_type="teacher_session_log",
        resource_id=session.id,
        method=request.method,
        path=request.url.path,
        metadata={
            "teacher_id": target_teacher.id,
            "date": payload.session_date.isoformat(),
            "duration_minutes": duration_minutes,
            "amount_dzd": money(amount_dzd),
            "attendance_linked": attendance_linked,
        },
    )
    await db.commit()
    return _session_out(
        session,
        teacher_map={target_teacher.id: target_teacher.full_name},
        class_map={payload.class_id: class_name} if (payload.class_id and class_name) else {},
    )


@router.patch("/sessions/{session_id}", response_model=SessionLogOut)
async def update_session_log(
    session_id: str,
    payload: SessionLogUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    session = await db.get(TeacherSessionLog, session_id)
    if session is None or session.school_id != school_id:
        raise HTTPException(status_code=404, detail="Seance introuvable.")
    if await _is_month_paid(db, school_id, session.teacher_id, session.session_date.strftime("%Y-%m")):
        raise HTTPException(status_code=409, detail="Ce mois de vacation est deja cloture et paye.")

    if payload.course_name is not None:
        session.course_name = payload.course_name.strip()
    if payload.session_date is not None:
        session.session_date = payload.session_date
    if payload.start_time is not None:
        session.start_time = payload.start_time
    if payload.end_time is not None:
        session.end_time = payload.end_time
    if payload.session_type is not None:
        session.session_type = payload.session_type
    if payload.notes is not None:
        session.notes = _clean_optional(payload.notes)

    try:
        session.duration_minutes = duration_minutes_between(session.start_time, session.end_time)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.hourly_rate_dzd is not None:
        session.hourly_rate_dzd = dec(payload.hourly_rate_dzd)
    elif payload.session_type is not None:
        profile = await _load_profile(db, school_id, session.teacher_id)
        session.hourly_rate_dzd = rate_for_session_type(profile, session.session_type)

    session.amount_dzd = compute_session_amount(session.duration_minutes, session.hourly_rate_dzd)
    session.updated_at = datetime.now(timezone.utc)

    await record_audit_event(
        db,
        action="vacations.session_updated",
        actor=current_user,
        school_id=school_id,
        resource_type="teacher_session_log",
        resource_id=session.id,
        method=request.method,
        path=request.url.path,
        metadata={"duration_minutes": session.duration_minutes, "amount_dzd": money(session.amount_dzd)},
    )
    await db.commit()
    teacher = await db.get(User, session.teacher_id)
    cls = await db.get(Class, session.class_id) if session.class_id else None
    return _session_out(
        session,
        teacher_map={session.teacher_id: teacher.full_name if teacher else ""},
        class_map={session.class_id: cls.name} if (session.class_id and cls) else {},
    )


@router.delete("/sessions/{session_id}")
async def delete_session_log(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_staff_or_teacher(current_user)
    session = await db.get(TeacherSessionLog, session_id)
    if session is None or session.school_id != school_id:
        raise HTTPException(status_code=404, detail="Seance introuvable.")

    if current_user.role == UserRole.teacher:
        if session.teacher_id != current_user.id:
            raise HTTPException(status_code=403, detail="Acces refuse.")
        if session.status != "pointed":
            raise HTTPException(status_code=400, detail="Une seance deja traitee ne peut plus etre supprimee.")
    elif await _is_month_paid(db, school_id, session.teacher_id, session.session_date.strftime("%Y-%m")):
        raise HTTPException(status_code=409, detail="Ce mois de vacation est deja cloture et paye.")

    await record_audit_event(
        db,
        action="vacations.session_deleted",
        actor=current_user,
        school_id=school_id,
        resource_type="teacher_session_log",
        resource_id=session.id,
        method=request.method,
        path=request.url.path,
        metadata={"teacher_id": session.teacher_id, "date": session.session_date.isoformat()},
    )
    await db.delete(session)
    await db.commit()
    return {"deleted": True}


@router.post("/sessions/{session_id}/validate", response_model=SessionLogOut)
async def validate_session(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    session = await db.get(TeacherSessionLog, session_id)
    if session is None or session.school_id != school_id:
        raise HTTPException(status_code=404, detail="Seance introuvable.")
    if await _is_month_paid(db, school_id, session.teacher_id, session.session_date.strftime("%Y-%m")):
        raise HTTPException(status_code=409, detail="Ce mois de vacation est deja cloture et paye.")

    # Refresh hourly rate if it was still 0 when pointed before rate configuration
    if dec(session.hourly_rate_dzd) <= 0:
        profile = await _load_profile(db, school_id, session.teacher_id)
        session.hourly_rate_dzd = rate_for_session_type(profile, session.session_type)
    session.amount_dzd = compute_session_amount(session.duration_minutes, session.hourly_rate_dzd)

    now = datetime.now(timezone.utc)
    session.status = "validated"
    session.rejection_reason = None
    session.validated_by = current_user.id
    session.validated_at = now
    session.updated_at = now

    await record_audit_event(
        db,
        action="vacations.session_validated",
        actor=current_user,
        school_id=school_id,
        resource_type="teacher_session_log",
        resource_id=session.id,
        method=request.method,
        path=request.url.path,
        metadata={"teacher_id": session.teacher_id, "amount_dzd": money(session.amount_dzd)},
    )
    await db.commit()
    teacher = await db.get(User, session.teacher_id)
    cls = await db.get(Class, session.class_id) if session.class_id else None
    return _session_out(
        session,
        teacher_map={session.teacher_id: teacher.full_name if teacher else ""},
        class_map={session.class_id: cls.name} if (session.class_id and cls) else {},
    )


@router.post("/sessions/{session_id}/reject", response_model=SessionLogOut)
async def reject_session(
    session_id: str,
    payload: SessionRejectPayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    session = await db.get(TeacherSessionLog, session_id)
    if session is None or session.school_id != school_id:
        raise HTTPException(status_code=404, detail="Seance introuvable.")
    if await _is_month_paid(db, school_id, session.teacher_id, session.session_date.strftime("%Y-%m")):
        raise HTTPException(status_code=409, detail="Ce mois de vacation est deja cloture et paye.")

    now = datetime.now(timezone.utc)
    reason = payload.reason.strip()
    session.status = "rejected"
    session.rejection_reason = reason
    session.validated_by = current_user.id
    session.validated_at = now
    session.updated_at = now

    await create_notification(
        db,
        user_id=session.teacher_id,
        title="Seance de vacation refusee",
        content=f"Votre seance du {session.session_date.strftime('%d/%m/%Y')} ({session.course_name}) a ete refusee : {reason}",
        type="WARNING",
        school_id=school_id,
    )
    await record_audit_event(
        db,
        action="vacations.session_rejected",
        actor=current_user,
        school_id=school_id,
        resource_type="teacher_session_log",
        resource_id=session.id,
        method=request.method,
        path=request.url.path,
        metadata={"teacher_id": session.teacher_id, "reason": reason},
    )
    await db.commit()
    teacher = await db.get(User, session.teacher_id)
    cls = await db.get(Class, session.class_id) if session.class_id else None
    return _session_out(
        session,
        teacher_map={session.teacher_id: teacher.full_name if teacher else ""},
        class_map={session.class_id: cls.name} if (session.class_id and cls) else {},
    )


@router.post("/sessions/bulk-validate")
async def bulk_validate_sessions(
    payload: BulkValidatePayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Validate all pending pointed sessions for a month (or for one teacher) in 1 click."""
    school_id = _require_admin(current_user)
    month_str, start_day, end_excl = _safe_month(payload.month)

    paid_teachers = set(
        (
            await db.execute(
                select(VacationMonthlyClosure.teacher_id).where(
                    VacationMonthlyClosure.school_id == school_id,
                    VacationMonthlyClosure.month == month_str,
                    VacationMonthlyClosure.status == "paid",
                )
            )
        ).scalars().all()
    )

    stmt = select(TeacherSessionLog).where(
        TeacherSessionLog.school_id == school_id,
        TeacherSessionLog.status == "pointed",
        TeacherSessionLog.session_date >= start_day,
        TeacherSessionLog.session_date < end_excl,
    )
    if payload.teacher_id:
        stmt = stmt.where(TeacherSessionLog.teacher_id == payload.teacher_id)

    sessions = (await db.execute(stmt)).scalars().all()
    profiles = {
        p.teacher_id: p
        for p in (
            await db.execute(
                select(TeacherVacationProfile).where(TeacherVacationProfile.school_id == school_id)
            )
        ).scalars().all()
    }
    now = datetime.now(timezone.utc)
    validated = 0
    for s in sessions:
        if s.teacher_id in paid_teachers:
            continue
        if dec(s.hourly_rate_dzd) <= 0:
            s.hourly_rate_dzd = rate_for_session_type(profiles.get(s.teacher_id), s.session_type)
        s.amount_dzd = compute_session_amount(s.duration_minutes, s.hourly_rate_dzd)
        s.status = "validated"
        s.rejection_reason = None
        s.validated_by = current_user.id
        s.validated_at = now
        s.updated_at = now
        validated += 1

    await record_audit_event(
        db,
        action="vacations.bulk_validated",
        actor=current_user,
        school_id=school_id,
        resource_type="vacation_month",
        resource_id=month_str,
        method=request.method,
        path=request.url.path,
        metadata={"month": month_str, "teacher_id": payload.teacher_id, "validated": validated},
    )
    await db.commit()
    return {"month": month_str, "validated": validated}


# ── Auto-Sync Pointed Sessions From Attendance + Timetable + Lessons ─────────


@router.post("/sync-month")
async def sync_month_from_attendance_and_timetable(
    payload: SyncMonthPayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Automatically link real pointed sessions (Attendance + LessonEntry + ScheduleSlot) into monthly vacations."""
    school_id = _require_admin(current_user)
    month_str, start_day, end_excl = _safe_month(payload.month)
    today = current_algeria_date()
    effective_end_excl = min(end_excl, date.fromordinal(today.toordinal() + 1))

    if effective_end_excl <= start_day:
        return {"month": month_str, "created": 0, "skipped": 0, "attendance_linked": 0}

    start_dt = datetime.combine(start_day, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(effective_end_excl, time.min, tzinfo=timezone.utc)

    # 1. Load active teachers & profiles
    active_teacher_ids = set(
        (
            await db.execute(
                select(User.id).where(
                    User.school_id == school_id,
                    User.role == UserRole.teacher,
                    User.deactivated_at.is_(None),
                )
            )
        ).scalars().all()
    )
    profiles = {
        p.teacher_id: p
        for p in (
            await db.execute(
                select(TeacherVacationProfile).where(TeacherVacationProfile.school_id == school_id)
            )
        ).scalars().all()
    }
    paid_teachers = set(
        (
            await db.execute(
                select(VacationMonthlyClosure.teacher_id).where(
                    VacationMonthlyClosure.school_id == school_id,
                    VacationMonthlyClosure.month == month_str,
                    VacationMonthlyClosure.status == "paid",
                )
            )
        ).scalars().all()
    )

    # 2. Load attendance proofs: (teacher_id, class_id, day)
    att_rows = (
        await db.execute(
            select(Attendance.recorded_by, Attendance.class_id, Attendance.date).where(
                Attendance.school_id == school_id,
                Attendance.recorded_by.is_not(None),
                Attendance.date >= start_dt,
                Attendance.date < end_dt,
            )
        )
    ).all()
    attendance_proofs: set[tuple[str, str, date]] = set()
    for rec_by, cid, dt in att_rows:
        if rec_by in active_teacher_ids and cid and dt:
            local_d = dt.astimezone(ALGERIA_TZ).date() if dt.tzinfo else dt.date()
            attendance_proofs.add((rec_by, cid, local_d))

    # 3. Load lesson diary entries: (teacher_id, class_id, day) -> (course_id, subject)
    lesson_rows = (
        await db.execute(
            select(LessonEntry.teacher_id, LessonEntry.class_id, LessonEntry.session_date, LessonEntry.course_id, LessonEntry.subject).where(
                LessonEntry.school_id == school_id,
                LessonEntry.teacher_id.is_not(None),
                LessonEntry.session_date >= start_dt,
                LessonEntry.session_date < end_dt,
            )
        )
    ).all()
    lesson_proofs: dict[tuple[str, str, date], tuple[Optional[str], str]] = {}
    for tid, cid, dt, course_id, subj in lesson_rows:
        if tid in active_teacher_ids and cid and dt:
            local_d = dt.astimezone(ALGERIA_TZ).date() if dt.tzinfo else dt.date()
            lesson_proofs.setdefault((tid, cid, local_d), (course_id, subj))

    # 4. Load timetable slots with cancellations
    slots = (
        await db.execute(
            select(ScheduleSlot)
            .options(selectinload(ScheduleSlot.cancellations))
            .where(ScheduleSlot.school_id == school_id)
        )
    ).scalars().all()

    # 5. Existing session logs for idempotency
    existing = (
        await db.execute(
            select(TeacherSessionLog).where(
                TeacherSessionLog.school_id == school_id,
                TeacherSessionLog.session_date >= start_day,
                TeacherSessionLog.session_date < end_excl,
            )
        )
    ).scalars().all()
    existing_slot_keys = {(e.teacher_id, e.schedule_slot_id, e.session_date, e.start_time) for e in existing if e.schedule_slot_id}
    existing_class_keys = {(e.teacher_id, e.class_id, e.session_date, e.start_time) for e in existing}
    matched_proof_keys: set[tuple[str, str, date]] = set()

    now = datetime.now(timezone.utc)
    created = 0
    skipped = 0
    att_linked_count = 0

    for day in iter_dates_between(start_day, effective_end_excl):
        day_iso = day.isoformat()
        dow = day.weekday()
        for slot in slots:
            if slot.teacher_id not in active_teacher_ids or slot.teacher_id in paid_teachers:
                continue
            cancellations = slot.cancellations or []
            occurrences: list[tuple[str, str, str]] = []
            if slot.day_of_week == dow and not any(c.cancelled_date == day_iso for c in cancellations):
                occurrences.append((slot.start_time, slot.end_time, "CM"))
            for c in cancellations:
                if c.replacement_date == day_iso:
                    occurrences.append((c.replacement_start_time or slot.start_time, c.replacement_end_time or slot.end_time, "makeup"))

            for st, et, stype in occurrences:
                proof_key = (slot.teacher_id, slot.class_id, day)
                has_att = proof_key in attendance_proofs
                has_lesson = proof_key in lesson_proofs
                if not has_att and not has_lesson:
                    continue
                matched_proof_keys.add(proof_key)

                if (slot.teacher_id, slot.id, day, st) in existing_slot_keys or (slot.teacher_id, slot.class_id, day, st) in existing_class_keys:
                    skipped += 1
                    continue

                dur = duration_minutes_between(st, et)
                rate = rate_for_session_type(profiles.get(slot.teacher_id), stype)
                amt = compute_session_amount(dur, rate)
                db.add(
                    TeacherSessionLog(
                        id=str(uuid.uuid4()),
                        school_id=school_id,
                        teacher_id=slot.teacher_id,
                        class_id=slot.class_id,
                        course_id=slot.course_id,
                        schedule_slot_id=slot.id,
                        course_name=slot.course_name,
                        session_date=day,
                        start_time=st,
                        end_time=et,
                        duration_minutes=dur,
                        session_type=stype,
                        status="validated" if payload.auto_validate else "pointed",
                        source="attendance_sync" if has_att else "lesson_sync",
                        attendance_linked=has_att,
                        hourly_rate_dzd=rate,
                        amount_dzd=amt,
                        recorded_by=current_user.id,
                        validated_by=current_user.id if payload.auto_validate else None,
                        validated_at=now if payload.auto_validate else None,
                        created_at=now,
                        updated_at=now,
                    )
                )
                existing_slot_keys.add((slot.teacher_id, slot.id, day, st))
                existing_class_keys.add((slot.teacher_id, slot.class_id, day, st))
                created += 1
                if has_att:
                    att_linked_count += 1

    # 6. Also capture attendance / lesson proofs outside fixed timetable slots (default 1h30)
    all_proof_keys = attendance_proofs | set(lesson_proofs.keys())
    unmatched = sorted(all_proof_keys - matched_proof_keys, key=lambda x: (x[2], x[0], x[1]))
    if unmatched:
        class_names = dict(
            (await db.execute(select(Class.id, Class.name).where(Class.school_id == school_id))).all()
        )
        for tid, cid, day in unmatched:
            if tid in paid_teachers:
                continue
            if any(k[0] == tid and k[1] == cid and k[2] == day for k in existing_class_keys):
                skipped += 1
                continue
            has_att = (tid, cid, day) in attendance_proofs
            lesson_info = lesson_proofs.get((tid, cid, day))
            course_id = lesson_info[0] if lesson_info else None
            course_name = lesson_info[1] if lesson_info else f"Seance {class_names.get(cid, '')}".strip()
            rate = rate_for_session_type(profiles.get(tid), "CM")
            amt = compute_session_amount(90, rate)
            db.add(
                TeacherSessionLog(
                    id=str(uuid.uuid4()),
                    school_id=school_id,
                    teacher_id=tid,
                    class_id=cid,
                    course_id=course_id,
                    schedule_slot_id=None,
                    course_name=course_name or "Seance pointee",
                    session_date=day,
                    start_time="08:00",
                    end_time="09:30",
                    duration_minutes=90,
                    session_type="CM",
                    status="validated" if payload.auto_validate else "pointed",
                    source="attendance_sync" if has_att else "lesson_sync",
                    attendance_linked=has_att,
                    hourly_rate_dzd=rate,
                    amount_dzd=amt,
                    recorded_by=current_user.id,
                    validated_by=current_user.id if payload.auto_validate else None,
                    validated_at=now if payload.auto_validate else None,
                    created_at=now,
                    updated_at=now,
                )
            )
            existing_class_keys.add((tid, cid, day, "08:00"))
            created += 1
            if has_att:
                att_linked_count += 1

    await record_audit_event(
        db,
        action="vacations.month_synced",
        actor=current_user,
        school_id=school_id,
        resource_type="vacation_month",
        resource_id=month_str,
        method=request.method,
        path=request.url.path,
        metadata={"month": month_str, "created": created, "skipped": skipped, "attendance_linked": att_linked_count},
    )
    await db.commit()
    return {
        "month": month_str,
        "created": created,
        "skipped": skipped,
        "attendance_linked": att_linked_count,
    }


# ── Monthly Summary & Payroll Closures ───────────────────────────────────────


async def _compute_monthly_summary(
    db: AsyncSession,
    *,
    school_id: str,
    month_str: str,
    start_day: date,
    end_excl: date,
    teacher_id_filter: Optional[str] = None,
) -> dict:
    teacher_stmt = select(User).where(
        User.school_id == school_id,
        User.role == UserRole.teacher,
        User.deactivated_at.is_(None),
    )
    if teacher_id_filter:
        teacher_stmt = teacher_stmt.where(User.id == teacher_id_filter)
    teachers = (await db.execute(teacher_stmt.order_by(User.full_name.asc()))).scalars().all()

    prof_stmt = select(TeacherVacationProfile).where(TeacherVacationProfile.school_id == school_id)
    if teacher_id_filter:
        prof_stmt = prof_stmt.where(TeacherVacationProfile.teacher_id == teacher_id_filter)
    profiles = {p.teacher_id: p for p in (await db.execute(prof_stmt)).scalars().all()}

    sess_stmt = select(TeacherSessionLog).where(
        TeacherSessionLog.school_id == school_id,
        TeacherSessionLog.session_date >= start_day,
        TeacherSessionLog.session_date < end_excl,
    )
    if teacher_id_filter:
        sess_stmt = sess_stmt.where(TeacherSessionLog.teacher_id == teacher_id_filter)
    all_sessions = (await db.execute(sess_stmt)).scalars().all()
    sessions_by_teacher: dict[str, list[TeacherSessionLog]] = {}
    for s in all_sessions:
        sessions_by_teacher.setdefault(s.teacher_id, []).append(s)

    clos_stmt = select(VacationMonthlyClosure).where(
        VacationMonthlyClosure.school_id == school_id,
        VacationMonthlyClosure.month == month_str,
    )
    if teacher_id_filter:
        clos_stmt = clos_stmt.where(VacationMonthlyClosure.teacher_id == teacher_id_filter)
    closures = {c.teacher_id: c for c in (await db.execute(clos_stmt)).scalars().all()}

    rows = []
    tot_val_min = 0
    tot_pend_min = 0
    tot_val_sess = 0
    tot_pend_sess = 0
    tot_gross = Decimal("0.00")
    tot_tax = Decimal("0.00")
    tot_net = Decimal("0.00")
    tot_pending_amt = Decimal("0.00")

    for t in teachers:
        prof = profiles.get(t.id)
        t_sessions = sessions_by_teacher.get(t.id, [])
        tax_pct = dec(prof.tax_rate_percent) if prof else Decimal("0.00")
        stats = summarize_teacher_sessions(t_sessions, tax_rate_percent=tax_pct)
        closure = closures.get(t.id)

        tot_val_min += stats["validated_minutes"]
        tot_pend_min += stats["pending_minutes"]
        tot_val_sess += stats["validated_sessions"]
        tot_pend_sess += stats["pending_sessions"]
        tot_gross += dec(stats["gross_amount_dzd"])
        tot_tax += dec(stats["tax_amount_dzd"])
        tot_net += dec(stats["net_amount_dzd"])
        tot_pending_amt += dec(stats["pending_amount_dzd"])

        rows.append(
            {
                "teacher_id": t.id,
                "teacher_name": t.full_name,
                "teacher_email": t.email,
                "contract_type": prof.contract_type if prof else "vacataire",
                "hourly_rate_dzd": money(prof.hourly_rate_dzd) if prof else 0.0,
                "cm_rate_dzd": money(prof.cm_rate_dzd) if (prof and prof.cm_rate_dzd is not None) else None,
                "td_rate_dzd": money(prof.td_rate_dzd) if (prof and prof.td_rate_dzd is not None) else None,
                "tp_rate_dzd": money(prof.tp_rate_dzd) if (prof and prof.tp_rate_dzd is not None) else None,
                "bank_rib": prof.bank_rib if prof else None,
                "profile_configured": prof is not None,
                **stats,
                "closure_status": closure.status if closure else "open",
                "payment_reference": closure.payment_reference if closure else None,
                "paid_at": closure.paid_at if closure else None,
            }
        )

    school = await db.get(School, school_id)
    return {
        "month": month_str,
        "school_name": school.name if school else "",
        "totals": {
            "teachers_count": len(rows),
            "vacataires_count": sum(1 for r in rows if r["contract_type"] == "vacataire"),
            "validated_sessions": tot_val_sess,
            "pending_sessions": tot_pend_sess,
            "validated_hours": minutes_to_hours(tot_val_min),
            "pending_hours": minutes_to_hours(tot_pend_min),
            "gross_amount_dzd": money(tot_gross),
            "pending_amount_dzd": money(tot_pending_amt),
            "tax_amount_dzd": money(tot_tax),
            "net_amount_dzd": money(tot_net),
        },
        "teachers": rows,
    }


@router.get("/summary")
async def get_monthly_vacation_summary(
    month: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_staff_or_teacher(current_user)
    month_str, start_day, end_excl = _safe_month(month)
    teacher_filter = current_user.id if current_user.role == UserRole.teacher else None
    return await _compute_monthly_summary(
        db,
        school_id=school_id,
        month_str=month_str,
        start_day=start_day,
        end_excl=end_excl,
        teacher_id_filter=teacher_filter,
    )


@router.post("/closures")
async def upsert_monthly_closure(
    payload: ClosureUpsertPayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Approve or mark a teacher's monthly vacation payout as paid."""
    school_id = _require_admin(current_user)
    month_str, start_day, end_excl = _safe_month(payload.month)
    teacher = await db.get(User, payload.teacher_id)
    if teacher is None or teacher.school_id != school_id or teacher.role != UserRole.teacher:
        raise HTTPException(status_code=404, detail="Enseignant introuvable.")

    sessions = (
        await db.execute(
            select(TeacherSessionLog).where(
                TeacherSessionLog.school_id == school_id,
                TeacherSessionLog.teacher_id == teacher.id,
                TeacherSessionLog.session_date >= start_day,
                TeacherSessionLog.session_date < end_excl,
                TeacherSessionLog.status == "validated",
            )
        )
    ).scalars().all()

    profile = await _load_profile(db, school_id, teacher.id)
    tax_pct = dec(profile.tax_rate_percent) if profile else Decimal("0.00")
    total_minutes = sum(int(s.duration_minutes or 0) for s in sessions)
    gross = sum((dec(s.amount_dzd) for s in sessions), Decimal("0.00"))
    tax_amt, net_amt = compute_net_with_tax(gross, tax_pct)

    existing = (
        await db.execute(
            select(VacationMonthlyClosure).where(
                VacationMonthlyClosure.school_id == school_id,
                VacationMonthlyClosure.teacher_id == teacher.id,
                VacationMonthlyClosure.month == month_str,
            )
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if existing is None:
        existing = VacationMonthlyClosure(
            id=str(uuid.uuid4()),
            school_id=school_id,
            teacher_id=teacher.id,
            month=month_str,
            created_at=now,
        )
        db.add(existing)

    existing.total_sessions = len(sessions)
    existing.total_minutes = total_minutes
    existing.gross_amount_dzd = gross
    existing.tax_rate_percent = tax_pct
    existing.tax_amount_dzd = tax_amt
    existing.net_amount_dzd = net_amt
    existing.status = payload.status
    existing.payment_reference = _clean_optional(payload.payment_reference)
    existing.notes = _clean_optional(payload.notes)
    existing.approved_by = current_user.id
    existing.approved_at = now
    if payload.status == "paid":
        existing.paid_at = now
    existing.updated_at = now

    label_status = "payee" if payload.status == "paid" else "approuvee"
    await create_notification(
        db,
        user_id=teacher.id,
        title=f"Vacation {month_str} {label_status}",
        content=(
            f"Votre recapitulatif de vacation pour {month_str} ({minutes_to_hours(total_minutes)} h, "
            f"net {format_da(net_amt)}) a ete marque {label_status}."
        ),
        type="INFO",
        school_id=school_id,
    )
    await record_audit_event(
        db,
        action="vacations.closure_updated",
        actor=current_user,
        school_id=school_id,
        resource_type="vacation_monthly_closure",
        resource_id=f"{teacher.id}:{month_str}",
        method=request.method,
        path=request.url.path,
        metadata={"status": payload.status, "net_amount_dzd": money(net_amt), "hours": minutes_to_hours(total_minutes)},
    )
    await db.commit()
    return {
        "id": existing.id,
        "teacher_id": teacher.id,
        "month": month_str,
        "status": existing.status,
        "total_sessions": existing.total_sessions,
        "total_hours": minutes_to_hours(existing.total_minutes),
        "gross_amount_dzd": money(existing.gross_amount_dzd),
        "tax_amount_dzd": money(existing.tax_amount_dzd),
        "net_amount_dzd": money(existing.net_amount_dzd),
        "payment_reference": existing.payment_reference,
        "paid_at": existing.paid_at,
    }


# ── Accounting CSV & Individual PDF Vacation Slip ────────────────────────────


@router.get("/export")
async def export_monthly_vacations_csv(
    month: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export Excel-ready UTF-8 CSV of the monthly vacation summary."""
    school_id = _require_admin(current_user)
    month_str, start_day, end_excl = _safe_month(month)
    summary = await _compute_monthly_summary(
        db, school_id=school_id, month_str=month_str, start_day=start_day, end_excl=end_excl
    )

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "Enseignant",
            "Email",
            "Contrat",
            "RIB / CCP",
            "Seances validees",
            "Heures validees",
            "Tarif horaire (DA/h)",
            "Montant Brut (DA)",
            "IRG (%)",
            "Retenue IRG (DA)",
            "Net a payer (DA)",
            "Statut mois",
            "Reference paiement",
        ]
    )
    from app.core.export_safety import csv_safe_cell

    for r in summary["teachers"]:
        writer.writerow(
            [
                csv_safe_cell(r["teacher_name"]),
                csv_safe_cell(r["teacher_email"]),
                csv_safe_cell(r["contract_type"]),
                csv_safe_cell(r["bank_rib"] or ""),
                r["validated_sessions"],
                f"{r['validated_hours']:.2f}".replace(".", ","),
                f"{r['hourly_rate_dzd']:.2f}".replace(".", ","),
                f"{r['gross_amount_dzd']:.2f}".replace(".", ","),
                f"{r['tax_rate_percent']:.2f}".replace(".", ","),
                f"{r['tax_amount_dzd']:.2f}".replace(".", ","),
                f"{r['net_amount_dzd']:.2f}".replace(".", ","),
                csv_safe_cell(r["closure_status"]),
                csv_safe_cell(r["payment_reference"] or ""),
            ]
        )

    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="vacations_{month_str}.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/summary/{teacher_id}/pdf")
async def download_teacher_vacation_slip_pdf(
    teacher_id: str,
    month: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Download a teacher's individual monthly vacation PDF statement."""
    school_id = _require_staff_or_teacher(current_user)
    if current_user.role == UserRole.teacher and current_user.id != teacher_id:
        raise HTTPException(status_code=403, detail="Vous ne pouvez consulter que votre propre fiche.")

    month_str, start_day, end_excl = _safe_month(month)
    teacher = await db.get(User, teacher_id)
    if teacher is None or teacher.school_id != school_id or teacher.role != UserRole.teacher:
        raise HTTPException(status_code=404, detail="Enseignant introuvable.")

    school = await db.get(School, school_id)
    profile = await _load_profile(db, school_id, teacher_id)
    closure = (
        await db.execute(
            select(VacationMonthlyClosure).where(
                VacationMonthlyClosure.school_id == school_id,
                VacationMonthlyClosure.teacher_id == teacher_id,
                VacationMonthlyClosure.month == month_str,
            )
        )
    ).scalar_one_or_none()
    sessions = (
        await db.execute(
            select(TeacherSessionLog)
            .where(
                TeacherSessionLog.school_id == school_id,
                TeacherSessionLog.teacher_id == teacher_id,
                TeacherSessionLog.session_date >= start_day,
                TeacherSessionLog.session_date < end_excl,
                TeacherSessionLog.status == "validated",
            )
            .order_by(TeacherSessionLog.session_date.asc(), TeacherSessionLog.start_time.asc())
        )
    ).scalars().all()

    c_ids = list({s.class_id for s in sessions if s.class_id})
    class_map: dict[str, str] = {}
    if c_ids:
        class_map = dict(
            (await db.execute(select(Class.id, Class.name).where(Class.school_id == school_id, Class.id.in_(c_ids)))).all()
        )

    tax_pct = dec(profile.tax_rate_percent) if profile else Decimal("0.00")
    stats = summarize_teacher_sessions(sessions, tax_rate_percent=tax_pct)
    city = ((school.tenant_config or {}).get("official_docs") or {}).get("school_city") if school else None

    pdf_bytes = render_vacation_slip_pdf(
        school_name=school.name if school else "Etablissement",
        teacher_name=teacher.full_name,
        teacher_email=teacher.email,
        contract_type=profile.contract_type if profile else "vacataire",
        month=month_str,
        bank_rib=profile.bank_rib if profile else None,
        sessions=[
            {
                "session_date": s.session_date.isoformat(),
                "course_name": s.course_name,
                "class_name": class_map.get(s.class_id or "") if s.class_id else "-",
                "session_type": s.session_type,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "duration_minutes": s.duration_minutes,
                "hourly_rate_dzd": money(s.hourly_rate_dzd),
                "amount_dzd": money(s.amount_dzd),
                "attendance_linked": bool(s.attendance_linked),
            }
            for s in sessions
        ],
        total_hours=stats["validated_hours"],
        gross_amount_dzd=stats["gross_amount_dzd"],
        tax_rate_percent=stats["tax_rate_percent"],
        tax_amount_dzd=stats["tax_amount_dzd"],
        net_amount_dzd=stats["net_amount_dzd"],
        closure_status=closure.status if closure else None,
        payment_reference=closure.payment_reference if closure else None,
        city=city or "Alger",
    )
    safe_name = "".join(ch if ch.isalnum() else "_" for ch in teacher.full_name.lower()).strip("_") or teacher_id
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="vacation_{safe_name}_{month_str}.pdf"',
            "Cache-Control": "no-store",
        },
    )
