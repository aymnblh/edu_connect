"""
Schedule / Planning Router
==========================
Manages the weekly timetable (fixed per trimester), one-off exam events,
and session cancellations with optional replacement dates.
"""
import re
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.access import assert_class_read_access, assert_class_write_access
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import (
    Class,
    ClassCourse,
    ClassMember,
    ScheduleExam,
    ScheduleSlot,
    Semester,
    SessionCancellation,
    StudentParent,
    User,
    UserRole,
)
from app.utils.notifications import create_notification

router = APIRouter(prefix="/schedule", tags=["Schedule / Planning"])

DAY_NAMES_FR = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
ALLOWED_SLOT_COLORS = {
    "teal",
    "indigo",
    "amber",
    "rose",
    "emerald",
    "sky",
    "violet",
    "orange",
    "cyan",
    "slate",
}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _valid_time_string(value: str) -> str:
    parts = value.split(":")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        raise ValueError("Le format de l'heure doit etre HH:MM")
    hours, minutes = (int(part) for part in parts)
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError("Le format de l'heure doit etre HH:MM")
    return f"{hours:02d}:{minutes:02d}"


def _valid_date_string(value: str) -> str:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Le format de la date doit etre YYYY-MM-DD")
    return value


def _date_label(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return value


def _valid_color(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    lowered = cleaned.lower()
    if lowered in ALLOWED_SLOT_COLORS:
        return lowered
    if _HEX_COLOR_RE.match(cleaned):
        return lowered
    raise ValueError("Couleur invalide")


def _normalize_optional_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    normalized = " ".join(value.strip().split())
    return normalized or None


class SlotCreate(BaseModel):
    class_id: str
    course_id: Optional[str] = None
    course_name: str
    teacher_id: str
    semester_id: Optional[str] = None
    day_of_week: int
    start_time: str
    end_time: str
    room: Optional[str] = None
    color: Optional[str] = None

    @field_validator("day_of_week")
    @classmethod
    def valid_day(cls, value: int) -> int:
        if not (0 <= value <= 6):
            raise ValueError("day_of_week doit etre entre 0 (Lundi) et 6 (Dimanche)")
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def valid_time(cls, value: str) -> str:
        return _valid_time_string(value)

    @field_validator("color")
    @classmethod
    def valid_slot_color(cls, value: Optional[str]) -> Optional[str]:
        return _valid_color(value)

    @field_validator("room")
    @classmethod
    def clean_room(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def valid_time_range(self):
        if self.start_time >= self.end_time:
            raise ValueError("L'heure de fin doit etre apres l'heure de debut")
        return self


class SlotUpdate(BaseModel):
    course_id: Optional[str] = None
    course_name: Optional[str] = None
    teacher_id: Optional[str] = None
    semester_id: Optional[str] = None
    clear_semester: bool = False
    day_of_week: Optional[int] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    room: Optional[str] = None
    color: Optional[str] = None

    @field_validator("day_of_week")
    @classmethod
    def valid_optional_day(cls, value: Optional[int]) -> Optional[int]:
        if value is not None and not (0 <= value <= 6):
            raise ValueError("day_of_week doit etre entre 0 (Lundi) et 6 (Dimanche)")
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def valid_optional_time(cls, value: Optional[str]) -> Optional[str]:
        return _valid_time_string(value) if value else value

    @field_validator("color")
    @classmethod
    def valid_optional_color(cls, value: Optional[str]) -> Optional[str]:
        return _valid_color(value)

    @field_validator("room")
    @classmethod
    def clean_room(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_text(value)


class CancellationCreate(BaseModel):
    cancelled_date: str
    reason: Optional[str] = None
    replacement_date: Optional[str] = None
    replacement_start_time: Optional[str] = None
    replacement_end_time: Optional[str] = None
    replacement_room: Optional[str] = None

    @field_validator("cancelled_date")
    @classmethod
    def valid_date(cls, value: str) -> str:
        return _valid_date_string(value)

    @field_validator("replacement_date")
    @classmethod
    def valid_replacement_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        return _valid_date_string(value.strip())

    @field_validator("replacement_start_time", "replacement_end_time")
    @classmethod
    def valid_replacement_time(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        return _valid_time_string(value.strip())

    @field_validator("reason", "replacement_room")
    @classmethod
    def clean_optional_fields(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def valid_replacement_fields(self):
        if (self.replacement_start_time or self.replacement_end_time or self.replacement_room) and not self.replacement_date:
            raise ValueError("La date de remplacement est obligatoire avec un horaire ou une salle de remplacement")
        if self.replacement_start_time and self.replacement_end_time and self.replacement_start_time >= self.replacement_end_time:
            raise ValueError("L'heure de fin du remplacement doit etre apres l'heure de debut")
        return self


class CancellationUpdate(BaseModel):
    reason: Optional[str] = None
    replacement_date: Optional[str] = None
    replacement_start_time: Optional[str] = None
    replacement_end_time: Optional[str] = None
    replacement_room: Optional[str] = None
    clear_replacement: bool = False

    @field_validator("replacement_date")
    @classmethod
    def valid_replacement_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        return _valid_date_string(value.strip())

    @field_validator("replacement_start_time", "replacement_end_time")
    @classmethod
    def valid_replacement_time(cls, value: Optional[str]) -> Optional[str]:
        if value is None or not value.strip():
            return None
        return _valid_time_string(value.strip())

    @field_validator("reason", "replacement_room")
    @classmethod
    def clean_optional_fields(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def valid_replacement_fields(self):
        if not self.clear_replacement:
            if (self.replacement_start_time or self.replacement_end_time or self.replacement_room) and not self.replacement_date:
                raise ValueError("La date de remplacement est obligatoire avec un horaire ou une salle de remplacement")
            if self.replacement_start_time and self.replacement_end_time and self.replacement_start_time >= self.replacement_end_time:
                raise ValueError("L'heure de fin du remplacement doit etre apres l'heure de debut")
        return self


class CancellationOut(BaseModel):
    id: str
    slot_id: str
    cancelled_date: str
    reason: Optional[str]
    replacement_date: Optional[str] = None
    replacement_start_time: Optional[str] = None
    replacement_end_time: Optional[str] = None
    replacement_room: Optional[str] = None
    cancelled_by: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SlotOut(BaseModel):
    id: str
    school_id: str
    class_id: str
    class_name: Optional[str] = None
    course_id: Optional[str] = None
    course_name: str
    teacher_id: str
    teacher_name: Optional[str] = None
    semester_id: Optional[str] = None
    semester_name: Optional[str] = None
    day_of_week: int
    day_name: str = ""
    start_time: str
    end_time: str
    room: Optional[str]
    color: Optional[str] = None
    created_by: str
    created_at: datetime
    updated_at: datetime
    cancellations: list[CancellationOut] = []

    model_config = {"from_attributes": True}


class CopyTrimesterRequest(BaseModel):
    source_semester_id: Optional[str] = None
    target_semester_id: Optional[str] = None
    target_all_trimesters: bool = False

    @model_validator(mode="after")
    def valid_target(self):
        if not self.target_all_trimesters and not self.target_semester_id:
            raise ValueError("Choisissez un trimestre cible ou tous les trimestres.")
        return self


class CopyTrimesterResponse(BaseModel):
    copied: int
    slots: list[SlotOut]


class ApplyYearRequest(BaseModel):
    source_semester_id: Optional[str] = None


class ApplyYearResponse(BaseModel):
    updated: int
    removed_duplicates: int
    slots: list[SlotOut]


class ExamCreate(BaseModel):
    class_id: str
    course_id: Optional[str] = None
    course_name: str
    exam_date: str
    start_time: str
    end_time: str
    room: Optional[str] = None
    description: Optional[str] = None

    @field_validator("course_name")
    @classmethod
    def valid_course_name(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("Le module est obligatoire")
        return normalized

    @field_validator("exam_date")
    @classmethod
    def valid_exam_date(cls, value: str) -> str:
        return _valid_date_string(value)

    @field_validator("start_time", "end_time")
    @classmethod
    def valid_exam_time(cls, value: str) -> str:
        return _valid_time_string(value)

    @field_validator("room", "description")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def valid_exam_time_range(self):
        if self.start_time >= self.end_time:
            raise ValueError("L'heure de fin doit etre apres l'heure de debut")
        return self


class ExamOut(BaseModel):
    id: str
    school_id: str
    class_id: str
    course_id: Optional[str] = None
    course_name: str
    exam_date: str
    start_time: str
    end_time: str
    room: Optional[str] = None
    description: Optional[str] = None
    created_by: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


async def _notify_class_parents(
    db: AsyncSession,
    class_id: str,
    school_id: str,
    title: str,
    content: str,
    notif_type: str = "INFO",
) -> None:
    parents_res = await db.execute(
        select(User)
        .join(StudentParent, StudentParent.parent_id == User.id)
        .join(ClassMember, ClassMember.student_id == StudentParent.student_id)
        .where(
            ClassMember.school_id == school_id,
            ClassMember.class_id == class_id,
            StudentParent.school_id == school_id,
            User.school_id == school_id,
        )
        .distinct()
    )
    parents = parents_res.scalars().all()
    for parent in parents:
        await create_notification(
            db,
            user_id=parent.id,
            title=title,
            content=content,
            type=notif_type,
            school_id=school_id,
        )


async def _notify_school_admins(
    db: AsyncSession,
    school_id: str,
    title: str,
    content: str,
    notif_type: str = "WARNING",
    exclude_user_id: Optional[str] = None,
) -> None:
    stmt = select(User).where(
        User.school_id == school_id,
        User.role.in_([UserRole.principal, UserRole.secretary]),
        User.deactivated_at.is_(None),
    )
    if exclude_user_id:
        stmt = stmt.where(User.id != exclude_user_id)
    admins_res = await db.execute(stmt)
    for admin in admins_res.scalars().all():
        await create_notification(
            db,
            user_id=admin.id,
            title=title,
            content=content,
            type=notif_type,
            school_id=school_id,
        )


def _build_cancellation_out(c: SessionCancellation) -> CancellationOut:
    return CancellationOut(
        id=c.id,
        slot_id=c.slot_id,
        cancelled_date=c.cancelled_date,
        reason=c.reason,
        replacement_date=c.replacement_date,
        replacement_start_time=c.replacement_start_time,
        replacement_end_time=c.replacement_end_time,
        replacement_room=c.replacement_room,
        cancelled_by=c.cancelled_by,
        created_at=c.created_at,
    )


def _build_slot_out(slot: ScheduleSlot) -> SlotOut:
    return SlotOut(
        id=slot.id,
        school_id=slot.school_id,
        class_id=slot.class_id,
        class_name=slot.cls.name if slot.cls else None,
        course_id=slot.course_id,
        course_name=slot.course_name,
        teacher_id=slot.teacher_id,
        teacher_name=slot.teacher.full_name if slot.teacher else None,
        semester_id=slot.semester_id,
        semester_name=slot.semester.name if slot.semester else None,
        day_of_week=slot.day_of_week,
        day_name=DAY_NAMES_FR[slot.day_of_week] if 0 <= slot.day_of_week <= 6 else "",
        start_time=slot.start_time,
        end_time=slot.end_time,
        room=slot.room,
        color=slot.color,
        created_by=slot.created_by,
        created_at=slot.created_at,
        updated_at=slot.updated_at,
        cancellations=[_build_cancellation_out(c) for c in slot.cancellations],
    )


async def _load_slot(db: AsyncSession, slot_id: str, *, school_id: str | None = None) -> ScheduleSlot:
    stmt = select(ScheduleSlot).where(ScheduleSlot.id == slot_id)
    if school_id:
        stmt = stmt.where(ScheduleSlot.school_id == school_id)

    res = await db.execute(
        stmt.options(
            selectinload(ScheduleSlot.cls),
            selectinload(ScheduleSlot.teacher),
            selectinload(ScheduleSlot.semester),
            selectinload(ScheduleSlot.cancellations),
        )
    )
    slot = res.scalar_one_or_none()
    if not slot:
        raise HTTPException(status_code=404, detail="Creneau introuvable.")
    return slot


async def _verify_semester_in_school(db: AsyncSession, semester_id: str, school_id: str) -> Semester:
    res = await db.execute(
        select(Semester).where(
            Semester.id == semester_id,
            Semester.school_id == school_id,
        )
    )
    semester = res.scalar_one_or_none()
    if not semester:
        raise HTTPException(status_code=404, detail="Trimestre introuvable dans cet etablissement.")
    return semester


def _resolve_replacement_values(
    slot: ScheduleSlot,
    cancelled_date: str,
    replacement_date: Optional[str],
    replacement_start_time: Optional[str],
    replacement_end_time: Optional[str],
    replacement_room: Optional[str],
) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    if not replacement_date:
        return None, None, None, None
    rep_start = replacement_start_time or slot.start_time
    rep_end = replacement_end_time or slot.end_time
    if rep_start >= rep_end:
        raise HTTPException(
            status_code=422,
            detail="L'heure de fin du remplacement doit etre apres l'heure de debut.",
        )
    if (replacement_date, rep_start, rep_end) == (cancelled_date, slot.start_time, slot.end_time):
        raise HTTPException(
            status_code=422,
            detail="La date ou l'horaire de remplacement doit differer de la seance annulee.",
        )
    rep_room = replacement_room if replacement_room is not None else slot.room
    return replacement_date, rep_start, rep_end, rep_room


def _format_absence_message(
    slot: ScheduleSlot,
    cancelled_date: str,
    reason: Optional[str],
    replacement_date: Optional[str],
    replacement_start_time: Optional[str],
    replacement_end_time: Optional[str],
    replacement_room: Optional[str],
) -> tuple[str, str]:
    day_name = DAY_NAMES_FR[slot.day_of_week] if 0 <= slot.day_of_week <= 6 else ""
    reason_text = f" Motif : {reason}." if reason else ""
    cancelled_label = _date_label(cancelled_date)
    if replacement_date:
        rep_label = _date_label(replacement_date)
        rep_start = replacement_start_time or slot.start_time
        rep_end = replacement_end_time or slot.end_time
        room_part = f" en salle {replacement_room}" if replacement_room else ""
        title = f"Cours reporte - {slot.course_name}"
        content = (
            f"Le cours de {slot.course_name} prevu le {cancelled_label} "
            f"({day_name} {slot.start_time}-{slot.end_time}) est reporte au {rep_label} "
            f"de {rep_start} a {rep_end}{room_part}.{reason_text}"
        )
        return title, content

    title = f"Cours annule - {slot.course_name}"
    content = (
        f"Le cours de {slot.course_name} prevu le {cancelled_label} "
        f"({day_name} {slot.start_time}-{slot.end_time}) est annule.{reason_text}"
    )
    return title, content


@router.post("/", response_model=SlotOut, status_code=status.HTTP_201_CREATED)
async def create_slot(
    payload: SlotCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary only: add a slot to the weekly timetable."""
    if current_user.role not in [UserRole.principal, UserRole.secretary]:
        raise HTTPException(status_code=403, detail="Seule la direction peut gerer le planning.")

    cls_res = await db.execute(
        select(Class).where(
            Class.id == payload.class_id,
            Class.school_id == current_user.school_id,
        )
    )
    cls = cls_res.scalar_one_or_none()
    if not cls or cls.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Classe introuvable dans cet etablissement.")

    teacher_res = await db.execute(
        select(User).where(
            User.id == payload.teacher_id,
            User.school_id == current_user.school_id,
            User.role == UserRole.teacher,
        )
    )
    teacher = teacher_res.scalar_one_or_none()
    if not teacher or teacher.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Enseignant introuvable dans cet etablissement.")

    if payload.semester_id:
        await _verify_semester_in_school(db, payload.semester_id, current_user.school_id)

    slot = ScheduleSlot(
        id=str(uuid.uuid4()),
        school_id=current_user.school_id,
        class_id=payload.class_id,
        course_id=payload.course_id,
        course_name=payload.course_name,
        teacher_id=payload.teacher_id,
        semester_id=payload.semester_id,
        day_of_week=payload.day_of_week,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room,
        color=payload.color,
        created_by=current_user.id,
    )
    db.add(slot)
    await db.commit()

    day = DAY_NAMES_FR[payload.day_of_week]
    await _notify_class_parents(
        db,
        payload.class_id,
        current_user.school_id,
        title="Nouveau creneau ajoute",
        content=(
            f"La direction a ajoute un cours de {payload.course_name} "
            f"le {day} de {payload.start_time} a {payload.end_time}"
            + (f" (salle {payload.room})" if payload.room else "")
            + "."
        ),
        notif_type="INFO",
    )
    await db.commit()

    slot = await _load_slot(db, slot.id, school_id=current_user.school_id)
    return _build_slot_out(slot)


@router.get("/my", response_model=list[SlotOut])
async def get_my_teacher_schedule(
    semester_id: Optional[str] = None,
    scope: Optional[Literal["all", "year"]] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Teacher only: return all recurring timetable slots assigned to the current teacher."""
    if current_user.role != UserRole.teacher or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve aux enseignants.")

    stmt = (
        select(ScheduleSlot)
        .where(
            ScheduleSlot.school_id == current_user.school_id,
            ScheduleSlot.teacher_id == current_user.id,
        )
    )
    if scope == "year":
        stmt = stmt.where(ScheduleSlot.semester_id.is_(None))
    elif semester_id:
        stmt = stmt.where(or_(ScheduleSlot.semester_id == semester_id, ScheduleSlot.semester_id.is_(None)))

    slots_res = await db.execute(
        stmt.options(
            selectinload(ScheduleSlot.cls),
            selectinload(ScheduleSlot.teacher),
            selectinload(ScheduleSlot.semester),
            selectinload(ScheduleSlot.cancellations),
        ).order_by(ScheduleSlot.day_of_week, ScheduleSlot.start_time)
    )
    return [_build_slot_out(slot) for slot in slots_res.scalars().all()]


@router.get("/class/{class_id}", response_model=list[SlotOut])
async def get_class_schedule(
    class_id: str,
    semester_id: Optional[str] = None,
    scope: Optional[Literal["all", "year"]] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cls = await assert_class_read_access(class_id, current_user, db)

    stmt = select(ScheduleSlot).where(
        ScheduleSlot.school_id == cls.school_id,
        ScheduleSlot.class_id == class_id,
    )
    if scope == "year":
        stmt = stmt.where(ScheduleSlot.semester_id.is_(None))
    elif semester_id:
        stmt = stmt.where(or_(ScheduleSlot.semester_id == semester_id, ScheduleSlot.semester_id.is_(None)))

    slots_res = await db.execute(
        stmt.options(
            selectinload(ScheduleSlot.cls),
            selectinload(ScheduleSlot.teacher),
            selectinload(ScheduleSlot.semester),
            selectinload(ScheduleSlot.cancellations),
        ).order_by(ScheduleSlot.day_of_week, ScheduleSlot.start_time)
    )
    slots = slots_res.scalars().all()
    return [_build_slot_out(slot) for slot in slots]


@router.post("/class/{class_id}/apply-year", response_model=ApplyYearResponse)
async def apply_schedule_to_full_year(
    class_id: str,
    payload: ApplyYearRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary only: apply a trimester's weekly schedule to repeat across the entire school year."""
    if current_user.role not in [UserRole.principal, UserRole.secretary]:
        raise HTTPException(status_code=403, detail="Seule la direction peut modifier la portee du planning.")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="Etablissement manquant.")

    cls_res = await db.execute(
        select(Class).where(
            Class.id == class_id,
            Class.school_id == current_user.school_id,
        )
    )
    if not cls_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Classe introuvable dans cet etablissement.")

    if payload.source_semester_id:
        await _verify_semester_in_school(db, payload.source_semester_id, current_user.school_id)

    source_stmt = select(ScheduleSlot).where(
        ScheduleSlot.school_id == current_user.school_id,
        ScheduleSlot.class_id == class_id,
    )
    if payload.source_semester_id:
        source_stmt = source_stmt.where(ScheduleSlot.semester_id == payload.source_semester_id)
    else:
        source_stmt = source_stmt.where(ScheduleSlot.semester_id.is_not(None))
    source_slots = (
        await db.execute(source_stmt.order_by(ScheduleSlot.day_of_week, ScheduleSlot.start_time))
    ).scalars().all()

    existing_year_slots = (
        await db.execute(
            select(ScheduleSlot).where(
                ScheduleSlot.school_id == current_user.school_id,
                ScheduleSlot.class_id == class_id,
                ScheduleSlot.semester_id.is_(None),
            )
        )
    ).scalars().all()
    existing_keys = {
        (s.day_of_week, s.start_time, s.end_time, s.course_name)
        for s in existing_year_slots
    }

    updated_ids: list[str] = []
    removed_duplicates = 0
    now = datetime.now(timezone.utc)
    for src in source_slots:
        key = (src.day_of_week, src.start_time, src.end_time, src.course_name)
        if key in existing_keys:
            await db.delete(src)
            removed_duplicates += 1
            continue
        existing_keys.add(key)
        src.semester_id = None
        src.updated_at = now
        updated_ids.append(src.id)

    await db.commit()

    refreshed_slots: list[SlotOut] = []
    for slot_id in updated_ids:
        loaded = await _load_slot(db, slot_id, school_id=current_user.school_id)
        refreshed_slots.append(_build_slot_out(loaded))

    return ApplyYearResponse(
        updated=len(updated_ids),
        removed_duplicates=removed_duplicates,
        slots=refreshed_slots,
    )


@router.post("/class/{class_id}/copy-trimester", response_model=CopyTrimesterResponse)
async def copy_trimester_schedule(
    class_id: str,
    payload: CopyTrimesterRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary only: clone a class timetable to another trimester or all other trimesters."""
    if current_user.role not in [UserRole.principal, UserRole.secretary]:
        raise HTTPException(status_code=403, detail="Seule la direction peut dupliquer le planning.")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="Etablissement manquant.")

    cls_res = await db.execute(
        select(Class).where(
            Class.id == class_id,
            Class.school_id == current_user.school_id,
        )
    )
    if not cls_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Classe introuvable dans cet etablissement.")

    if payload.target_all_trimesters:
        sem_rows = (
            await db.execute(
                select(Semester)
                .where(Semester.school_id == current_user.school_id)
                .order_by(Semester.start_date.asc())
            )
        ).scalars().all()
        target_semester_ids = [
            sem.id for sem in sem_rows if sem.id != payload.source_semester_id
        ]
        if not target_semester_ids:
            raise HTTPException(status_code=404, detail="Aucun autre trimestre trouve dans cet etablissement.")
    else:
        assert payload.target_semester_id is not None
        await _verify_semester_in_school(db, payload.target_semester_id, current_user.school_id)
        target_semester_ids = [payload.target_semester_id]

    if payload.source_semester_id:
        await _verify_semester_in_school(db, payload.source_semester_id, current_user.school_id)

    source_stmt = select(ScheduleSlot).where(
        ScheduleSlot.school_id == current_user.school_id,
        ScheduleSlot.class_id == class_id,
    )
    if payload.source_semester_id:
        source_stmt = source_stmt.where(ScheduleSlot.semester_id == payload.source_semester_id)
    else:
        source_stmt = source_stmt.where(ScheduleSlot.semester_id.is_(None))
    source_slots = (await db.execute(source_stmt.order_by(ScheduleSlot.day_of_week, ScheduleSlot.start_time))).scalars().all()

    created_ids: list[str] = []
    for target_sem_id in target_semester_ids:
        existing_target = (
            await db.execute(
                select(ScheduleSlot).where(
                    ScheduleSlot.school_id == current_user.school_id,
                    ScheduleSlot.class_id == class_id,
                    ScheduleSlot.semester_id == target_sem_id,
                )
            )
        ).scalars().all()
        existing_keys = {
            (s.day_of_week, s.start_time, s.end_time, s.course_name)
            for s in existing_target
        }

        for src in source_slots:
            key = (src.day_of_week, src.start_time, src.end_time, src.course_name)
            if key in existing_keys:
                continue
            existing_keys.add(key)
            clone = ScheduleSlot(
                id=str(uuid.uuid4()),
                school_id=current_user.school_id,
                class_id=class_id,
                course_id=src.course_id,
                course_name=src.course_name,
                teacher_id=src.teacher_id,
                semester_id=target_sem_id,
                day_of_week=src.day_of_week,
                start_time=src.start_time,
                end_time=src.end_time,
                room=src.room,
                color=src.color,
                created_by=current_user.id,
            )
            db.add(clone)
            created_ids.append(clone.id)

    await db.commit()

    refreshed_slots: list[SlotOut] = []
    for slot_id in created_ids:
        loaded = await _load_slot(db, slot_id, school_id=current_user.school_id)
        refreshed_slots.append(_build_slot_out(loaded))

    return CopyTrimesterResponse(copied=len(created_ids), slots=refreshed_slots)


@router.post("/exams", response_model=ExamOut, status_code=status.HTTP_201_CREATED)
async def create_exam(
    payload: ExamCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Teacher/Admin: plan a one-off exam for a class and notify parents."""
    cls = await assert_class_write_access(payload.class_id, current_user, db)

    if payload.course_id:
        course_res = await db.execute(
            select(ClassCourse).where(
                ClassCourse.school_id == cls.school_id,
                ClassCourse.class_id == payload.class_id,
                ClassCourse.course_id == payload.course_id,
            )
        )
        if not course_res.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Module introuvable pour cette classe.")

    exam = ScheduleExam(
        id=str(uuid.uuid4()),
        school_id=cls.school_id,
        class_id=payload.class_id,
        course_id=payload.course_id,
        course_name=payload.course_name,
        exam_date=payload.exam_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room,
        description=payload.description,
        created_by=current_user.id,
    )
    db.add(exam)
    await db.flush()

    details = (
        f"Un examen de {payload.course_name} est planifie le {_date_label(payload.exam_date)} "
        f"de {payload.start_time} a {payload.end_time}"
        + (f" en salle {payload.room}" if payload.room else "")
        + "."
    )
    if payload.description:
        details = f"{details} {payload.description}"
    await _notify_class_parents(
        db,
        payload.class_id,
        cls.school_id,
        title=f"Examen planifie - {payload.course_name}",
        content=details,
        notif_type="INFO",
    )
    await db.commit()
    await db.refresh(exam)
    return _build_exam_out(exam)


@router.get("/class/{class_id}/exams", response_model=list[ExamOut])
async def list_class_exams(
    class_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cls = await assert_class_read_access(class_id, current_user, db)

    exams_res = await db.execute(
        select(ScheduleExam)
        .where(ScheduleExam.school_id == cls.school_id, ScheduleExam.class_id == class_id)
        .order_by(ScheduleExam.exam_date.asc(), ScheduleExam.start_time.asc())
    )
    return [_build_exam_out(exam) for exam in exams_res.scalars().all()]


@router.put("/{slot_id}", response_model=SlotOut)
async def update_slot(
    slot_id: str,
    payload: SlotUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary only: modify an existing slot and notify parents."""
    if current_user.role not in [UserRole.principal, UserRole.secretary]:
        raise HTTPException(status_code=403, detail="Seule la direction peut modifier le planning.")

    slot = await _load_slot(db, slot_id, school_id=current_user.school_id)
    if slot.school_id != current_user.school_id:
        raise HTTPException(status_code=403, detail="Acces refuse.")

    next_start_time = payload.start_time or slot.start_time
    next_end_time = payload.end_time or slot.end_time
    if next_start_time >= next_end_time:
        raise HTTPException(status_code=422, detail="L'heure de fin doit etre apres l'heure de debut.")

    changes: list[str] = []
    if payload.course_id is not None:
        slot.course_id = payload.course_id or None
    if payload.course_name and payload.course_name != slot.course_name:
        changes.append(f"matiere : {slot.course_name} -> {payload.course_name}")
        slot.course_name = payload.course_name
    if payload.teacher_id and payload.teacher_id != slot.teacher_id:
        teacher_res = await db.execute(
            select(User).where(
                User.id == payload.teacher_id,
                User.school_id == current_user.school_id,
                User.role == UserRole.teacher,
            )
        )
        if not teacher_res.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Enseignant introuvable dans cet etablissement.")
        slot.teacher_id = payload.teacher_id
        changes.append("enseignant modifie")
    if payload.clear_semester:
        slot.semester_id = None
    elif payload.semester_id is not None and payload.semester_id != slot.semester_id:
        if payload.semester_id:
            await _verify_semester_in_school(db, payload.semester_id, current_user.school_id)
            slot.semester_id = payload.semester_id
        else:
            slot.semester_id = None
    if payload.day_of_week is not None and payload.day_of_week != slot.day_of_week:
        changes.append(f"jour : {DAY_NAMES_FR[slot.day_of_week]} -> {DAY_NAMES_FR[payload.day_of_week]}")
        slot.day_of_week = payload.day_of_week
    if payload.start_time and payload.start_time != slot.start_time:
        changes.append(f"heure debut : {slot.start_time} -> {payload.start_time}")
        slot.start_time = payload.start_time
    if payload.end_time and payload.end_time != slot.end_time:
        changes.append(f"heure fin : {slot.end_time} -> {payload.end_time}")
        slot.end_time = payload.end_time
    if "room" in payload.model_fields_set:
        slot.room = payload.room
    if "color" in payload.model_fields_set:
        slot.color = payload.color

    slot.updated_at = datetime.now(timezone.utc)
    await db.commit()

    if changes:
        await _notify_class_parents(
            db,
            slot.class_id,
            slot.school_id,
            title="Planning modifie",
            content=(
                f"Le cours de {slot.course_name} a ete modifie par la direction. "
                f"Changements : {', '.join(changes)}."
            ),
            notif_type="WARNING",
        )
        await db.commit()

    slot = await _load_slot(db, slot_id, school_id=current_user.school_id)
    return _build_slot_out(slot)


@router.delete("/{slot_id}", status_code=status.HTTP_200_OK)
async def delete_slot(
    slot_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary only: remove a slot from the timetable."""
    if current_user.role not in [UserRole.principal, UserRole.secretary]:
        raise HTTPException(status_code=403, detail="Seule la direction peut supprimer un creneau.")

    slot = await _load_slot(db, slot_id, school_id=current_user.school_id)
    if slot.school_id != current_user.school_id:
        raise HTTPException(status_code=403, detail="Acces refuse.")

    class_id = slot.class_id
    course_name = slot.course_name
    day_name = DAY_NAMES_FR[slot.day_of_week]
    start_time = slot.start_time
    school_id = slot.school_id

    await db.delete(slot)
    await db.commit()

    await _notify_class_parents(
        db,
        class_id,
        school_id,
        title="Creneau supprime",
        content=(
            f"Le cours de {course_name} du {day_name} a {start_time} "
            f"a ete retire du planning par la direction."
        ),
        notif_type="WARNING",
    )
    await db.commit()
    return {"status": "success", "message": "Creneau supprime."}


def _assert_cancellation_permission(slot: ScheduleSlot, current_user: User) -> None:
    if slot.school_id != current_user.school_id:
        raise HTTPException(status_code=403, detail="Acces refuse.")
    if current_user.role == UserRole.teacher:
        if slot.teacher_id != current_user.id:
            raise HTTPException(status_code=403, detail="Vous ne pouvez modifier que vos propres seances.")
    elif current_user.role not in [UserRole.principal, UserRole.secretary]:
        raise HTTPException(status_code=403, detail="Non autorise.")


@router.post("/{slot_id}/cancel", response_model=CancellationOut, status_code=201)
async def cancel_session(
    slot_id: str,
    payload: CancellationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Teacher or administration: report absence on one session date with optional replacement and notify parents + admins."""
    slot = await _load_slot(db, slot_id, school_id=current_user.school_id)
    _assert_cancellation_permission(slot, current_user)

    existing_res = await db.execute(
        select(SessionCancellation).where(
            SessionCancellation.school_id == slot.school_id,
            SessionCancellation.slot_id == slot_id,
            SessionCancellation.cancelled_date == payload.cancelled_date,
        )
    )
    if existing_res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"La seance du {payload.cancelled_date} est deja annulee.")

    rep_date, rep_start, rep_end, rep_room = _resolve_replacement_values(
        slot,
        payload.cancelled_date,
        payload.replacement_date,
        payload.replacement_start_time,
        payload.replacement_end_time,
        payload.replacement_room,
    )

    cancellation = SessionCancellation(
        id=str(uuid.uuid4()),
        school_id=current_user.school_id,
        slot_id=slot_id,
        cancelled_date=payload.cancelled_date,
        reason=payload.reason,
        replacement_date=rep_date,
        replacement_start_time=rep_start,
        replacement_end_time=rep_end,
        replacement_room=rep_room,
        cancelled_by=current_user.id,
    )
    db.add(cancellation)
    await db.commit()

    title, content = _format_absence_message(
        slot,
        payload.cancelled_date,
        payload.reason,
        rep_date,
        rep_start,
        rep_end,
        rep_room,
    )
    await _notify_class_parents(
        db,
        slot.class_id,
        slot.school_id,
        title=title,
        content=content,
        notif_type="WARNING",
    )
    await _notify_school_admins(
        db,
        slot.school_id,
        title=title,
        content=content,
        notif_type="WARNING",
        exclude_user_id=current_user.id,
    )
    await db.commit()
    await db.refresh(cancellation)

    return _build_cancellation_out(cancellation)


@router.put("/{slot_id}/cancellations/{cancellation_id}", response_model=CancellationOut)
async def update_cancellation(
    slot_id: str,
    cancellation_id: str,
    payload: CancellationUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Teacher (owner) or administration: update reason or replacement date/time for a cancelled session."""
    slot = await _load_slot(db, slot_id, school_id=current_user.school_id)
    _assert_cancellation_permission(slot, current_user)

    res = await db.execute(
        select(SessionCancellation).where(
            SessionCancellation.id == cancellation_id,
            SessionCancellation.slot_id == slot_id,
            SessionCancellation.school_id == slot.school_id,
        )
    )
    cancellation = res.scalar_one_or_none()
    if not cancellation:
        raise HTTPException(status_code=404, detail="Absence introuvable.")

    if "reason" in payload.model_fields_set:
        cancellation.reason = payload.reason

    if payload.clear_replacement:
        cancellation.replacement_date = None
        cancellation.replacement_start_time = None
        cancellation.replacement_end_time = None
        cancellation.replacement_room = None
    elif payload.replacement_date is not None or "replacement_date" in payload.model_fields_set:
        rep_date, rep_start, rep_end, rep_room = _resolve_replacement_values(
            slot,
            cancellation.cancelled_date,
            payload.replacement_date,
            payload.replacement_start_time,
            payload.replacement_end_time,
            payload.replacement_room,
        )
        cancellation.replacement_date = rep_date
        cancellation.replacement_start_time = rep_start
        cancellation.replacement_end_time = rep_end
        cancellation.replacement_room = rep_room

    await db.commit()

    title, content = _format_absence_message(
        slot,
        cancellation.cancelled_date,
        cancellation.reason,
        cancellation.replacement_date,
        cancellation.replacement_start_time,
        cancellation.replacement_end_time,
        cancellation.replacement_room,
    )
    await _notify_class_parents(
        db,
        slot.class_id,
        slot.school_id,
        title=title,
        content=content,
        notif_type="WARNING",
    )
    await _notify_school_admins(
        db,
        slot.school_id,
        title=title,
        content=content,
        notif_type="WARNING",
        exclude_user_id=current_user.id,
    )
    await db.commit()
    await db.refresh(cancellation)
    return _build_cancellation_out(cancellation)


@router.delete("/{slot_id}/cancellations/{cancellation_id}", status_code=status.HTTP_200_OK)
async def delete_cancellation(
    slot_id: str,
    cancellation_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Teacher (owner) or administration: restore a cancelled session and notify parents + admins."""
    slot = await _load_slot(db, slot_id, school_id=current_user.school_id)
    _assert_cancellation_permission(slot, current_user)

    res = await db.execute(
        select(SessionCancellation).where(
            SessionCancellation.id == cancellation_id,
            SessionCancellation.slot_id == slot_id,
            SessionCancellation.school_id == slot.school_id,
        )
    )
    cancellation = res.scalar_one_or_none()
    if not cancellation:
        raise HTTPException(status_code=404, detail="Absence introuvable.")

    cancelled_date = cancellation.cancelled_date
    await db.delete(cancellation)
    await db.commit()

    date_label = _date_label(cancelled_date)
    title = f"Seance maintenue - {slot.course_name}"
    content = (
        f"Le cours de {slot.course_name} du {date_label} "
        f"({slot.start_time}-{slot.end_time}) est finalement maintenu comme prevu."
    )
    await _notify_class_parents(
        db,
        slot.class_id,
        slot.school_id,
        title=title,
        content=content,
        notif_type="INFO",
    )
    await _notify_school_admins(
        db,
        slot.school_id,
        title=title,
        content=content,
        notif_type="INFO",
        exclude_user_id=current_user.id,
    )
    await db.commit()
    return {"status": "success", "message": "Seance retablie."}


@router.get("/{slot_id}/cancellations", response_model=list[CancellationOut])
async def list_cancellations(
    slot_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all cancellations for a specific slot."""
    slot = await _load_slot(db, slot_id, school_id=current_user.school_id)
    await assert_class_read_access(slot.class_id, current_user, db)

    res = await db.execute(
        select(SessionCancellation)
        .where(
            SessionCancellation.school_id == slot.school_id,
            SessionCancellation.slot_id == slot_id,
        )
        .order_by(SessionCancellation.cancelled_date.desc())
    )
    return [_build_cancellation_out(c) for c in res.scalars().all()]
