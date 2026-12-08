import re
import secrets
import uuid
from datetime import datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import assert_teacher_for_class, teacher_course_scope
from app.core.audit import record_audit_event
from app.core.rate_limit import check_rate_limit
from app.core.rls import set_report_card_verify_code
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import (
    Attendance,
    Class,
    ClassCourse,
    ClassMember,
    ClassTeacher,
    Course,
    Grade,
    School,
    Semester,
    Student,
    StudentParent,
    User,
    UserRole,
)
from app.modules.academics.averages import load_grade_coefficients
from app.modules.reports.compute import AttendanceRow, CourseRow, StudentRow, build_report_cards, mention_for
from app.modules.reports.excel_export import build_grades_excel
from app.modules.reports.models import ReportCard
from app.modules.schools.calendar import school_year_label
from app.utils.notifications import create_notification

router = APIRouter(prefix="/report-cards", tags=["Report cards"])

ADMIN_ROLES = {UserRole.principal, UserRole.secretary}


class PublishRequest(BaseModel):
    class_id: str
    semester_id: str


class ReportCardSummary(BaseModel):
    id: str
    class_id: str
    semester_id: str
    student_id: str
    student_name: str
    class_name: str | None
    semester_name: str | None
    overall_average: float | None
    rank: int | None
    class_size: int
    published_at: datetime


class ReportCardOut(ReportCardSummary):
    data: dict


def _require_admin(user: User) -> str:
    if user.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Reserve a l'administration de l'etablissement.")
    if not user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")
    return user.school_id


async def _class_and_semester(db: AsyncSession, school_id: str, class_id: str, semester_id: str) -> tuple[Class, Semester]:
    cls = await db.get(Class, class_id)
    semester = await db.get(Semester, semester_id)
    if not cls or cls.school_id != school_id:
        raise HTTPException(status_code=404, detail="Classe introuvable.")
    if not semester or semester.school_id != school_id:
        raise HTTPException(status_code=404, detail="Trimestre introuvable.")
    return cls, semester


async def compute_class_report_cards(db: AsyncSession, cls: Class, semester: Semester) -> list[dict]:
    """Load the class's term data and build every student's report card."""
    # Whole days: semester bounds are stored as midnight of the first/last day.
    period_start = datetime.combine(semester.start_date.date(), time.min, tzinfo=timezone.utc)
    period_end = datetime.combine(semester.end_date.date() + timedelta(days=1), time.min, tzinfo=timezone.utc)
    students = (
        await db.execute(
            select(Student.id, Student.full_name, Student.student_id)
            .join(ClassMember, ClassMember.student_id == Student.id)
            .where(
                ClassMember.class_id == cls.id,
                ClassMember.school_id == cls.school_id,
                Student.school_id == cls.school_id,
                Student.archived_at.is_(None),
            )
            .order_by(Student.full_name)
        )
    ).all()
    courses = (
        await db.execute(
            select(Course.id, Course.name, func.coalesce(ClassCourse.coefficient, Course.coefficient))
            .join(ClassCourse, ClassCourse.course_id == Course.id)
            .where(ClassCourse.class_id == cls.id, ClassCourse.school_id == cls.school_id)
            .distinct()
        )
    ).all()
    grades = (
        await db.execute(
            select(Grade).where(
                Grade.class_id == cls.id,
                Grade.school_id == cls.school_id,
                Grade.is_approved.is_(True),
                Grade.date >= period_start,
                Grade.date < period_end,
            )
        )
    ).scalars().all()
    coefficients = await load_grade_coefficients(db, grades)
    attendance = (
        await db.execute(
            select(Attendance.student_id, Attendance.status, Attendance.is_justified).where(
                Attendance.class_id == cls.id,
                Attendance.school_id == cls.school_id,
                Attendance.date >= period_start,
                Attendance.date < period_end,
            )
        )
    ).all()
    school = await db.get(School, cls.school_id)

    cards = build_report_cards(
        students=[StudentRow(id=row[0], full_name=row[1], student_number=row[2]) for row in students],
        courses=[CourseRow(course_id=row[0], name=row[1], coefficient=row[2]) for row in courses],
        grades=grades,
        coefficients=coefficients,
        attendance=[
            AttendanceRow(
                student_id=row[0],
                status=row[1].value if hasattr(row[1], "value") else str(row[1]),
                is_justified=bool(row[2]),
            )
            for row in attendance
        ],
        meta={
            "school_name": school.name if school else None,
            "class_name": cls.name,
            "semester_name": semester.name,
            "period_start": semester.start_date.date().isoformat(),
            "period_end": semester.end_date.date().isoformat(),
        },
    )
    thresholds = (school.tenant_config or {}).get("mentions") if school else None
    for card in cards:
        card["mention"] = mention_for(card["overall_average"], thresholds)
    return cards


@router.get("/preview")
async def preview_report_cards(
    class_id: str = Query(...),
    semester_id: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Report cards as they would be published now (nothing is saved)."""
    school_id = _require_admin(current_user)
    cls, semester = await _class_and_semester(db, school_id, class_id, semester_id)
    return await compute_class_report_cards(db, cls, semester)


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip()).strip("_")
    return cleaned or "export"


@router.get("/export-excel")
async def export_report_cards_excel(
    class_id: str = Query(...),
    semester_id: str = Query(...),
    student_id: str | None = Query(default=None),
    lang: Literal["fr", "ar", "en"] = Query(default="fr"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export official Excel (.xlsx) grade transcripts for a whole class or a single student (approved grades only)."""
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")
    if current_user.role in ADMIN_ROLES:
        cls, semester = await _class_and_semester(db, current_user.school_id, class_id, semester_id)
        scope = None
    elif current_user.role == UserRole.teacher:
        cls = await assert_teacher_for_class(class_id, current_user, db, write=False)
        semester = await db.get(Semester, semester_id)
        if not semester or semester.school_id != current_user.school_id:
            raise HTTPException(status_code=404, detail="Trimestre introuvable.")
        scope = await teacher_course_scope(cls, current_user, db)
    else:
        raise HTTPException(status_code=403, detail="Reserve a l'administration et aux enseignants.")

    period_start = datetime.combine(semester.start_date.date(), time.min, tzinfo=timezone.utc)
    period_end = datetime.combine(semester.end_date.date() + timedelta(days=1), time.min, tzinfo=timezone.utc)

    student_rows = (
        await db.execute(
            select(Student.id, Student.full_name, Student.student_id, Student.date_of_birth, Student.place_of_birth)
            .join(ClassMember, ClassMember.student_id == Student.id)
            .where(
                ClassMember.class_id == cls.id,
                ClassMember.school_id == cls.school_id,
                Student.school_id == cls.school_id,
                Student.archived_at.is_(None),
            )
            .order_by(Student.full_name)
        )
    ).all()
    students = [
        {
            "id": row[0],
            "full_name": row[1],
            "student_number": row[2],
            "date_of_birth": row[3],
            "place_of_birth": row[4],
        }
        for row in student_rows
    ]
    target_student = None
    if student_id:
        target_student = next((st for st in students if st["id"] == student_id), None)
        if target_student is None:
            raise HTTPException(status_code=404, detail="Eleve introuvable dans cette classe.")

    course_rows = (
        await db.execute(
            select(
                Course.id,
                Course.name,
                func.coalesce(ClassCourse.coefficient, Course.coefficient),
                User.full_name,
            )
            .join(ClassCourse, ClassCourse.course_id == Course.id)
            .outerjoin(User, User.id == ClassCourse.teacher_id)
            .where(ClassCourse.class_id == cls.id, ClassCourse.school_id == cls.school_id)
        )
    ).all()
    courses: list[CourseRow] = []
    teachers_by_course: dict[str, str] = {}
    seen_courses: set[str] = set()
    for cid, cname, coef, tname in course_rows:
        if cid in seen_courses:
            continue
        if scope is not None and not scope.allows(cid, cname):
            continue
        seen_courses.add(cid)
        courses.append(CourseRow(course_id=cid, name=cname, coefficient=coef))
        if tname:
            teachers_by_course[cid] = tname

    grades_stmt = select(Grade).where(
        Grade.class_id == cls.id,
        Grade.school_id == cls.school_id,
        Grade.is_approved.is_(True),
        Grade.date >= period_start,
        Grade.date < period_end,
    )
    if scope is not None:
        grades_stmt = grades_stmt.where(scope.grade_filter())
    grades = (await db.execute(grades_stmt)).scalars().all()
    coefficients = await load_grade_coefficients(db, grades)

    attendance = (
        await db.execute(
            select(Attendance.student_id, Attendance.status, Attendance.is_justified).where(
                Attendance.class_id == cls.id,
                Attendance.school_id == cls.school_id,
                Attendance.date >= period_start,
                Attendance.date < period_end,
            )
        )
    ).all()

    school = await db.get(School, cls.school_id)
    tenant_cfg = (school.tenant_config or {}) if school else {}
    official_docs = tenant_cfg.get("official_docs") or {}
    academic_year = semester.academic_year or cls.academic_year or school_year_label(now=semester.start_date)

    xlsx_bytes = build_grades_excel(
        students=students,
        courses=courses,
        teachers_by_course=teachers_by_course,
        grades=grades,
        coefficients=coefficients,
        attendance=[
            AttendanceRow(
                student_id=row[0],
                status=row[1].value if hasattr(row[1], "value") else str(row[1]),
                is_justified=bool(row[2]),
            )
            for row in attendance
        ],
        meta={
            "school_name": school.name if school else "",
            "ministry_name": official_docs.get("ministry_name") or "",
            "education_directorate": official_docs.get("education_directorate") or "",
            "school_subtitle": official_docs.get("school_subtitle") or "",
            "school_city": official_docs.get("school_city") or "Alger",
            "director_title": official_docs.get("director_title") or "",
            "director_name": official_docs.get("director_name") or "",
            "class_name": cls.name,
            "semester_name": semester.name,
            "academic_year": academic_year,
        },
        mention_thresholds=tenant_cfg.get("mentions"),
        target_student_id=student_id,
        lang=lang,
        logo_data=school.logo_data if school else None,
    )

    base_name = (
        f"releve_{_safe_filename(target_student['full_name'])}_{_safe_filename(semester.name)}"
        if target_student
        else f"releve_classe_{_safe_filename(cls.name)}_{_safe_filename(semester.name)}"
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{base_name}.xlsx"'},
    )


@router.post("/publish")
async def publish_report_cards(
    payload: PublishRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Publish (or re-publish) the class's report cards for a term and notify parents."""
    school_id = _require_admin(current_user)
    cls, semester = await _class_and_semester(db, school_id, payload.class_id, payload.semester_id)
    cards = await compute_class_report_cards(db, cls, semester)

    # Keep each student's verification code, so cards already printed still check out.
    previous_codes = dict(
        (
            await db.execute(
                select(ReportCard.student_id, ReportCard.verify_code).where(
                    ReportCard.school_id == school_id,
                    ReportCard.class_id == cls.id,
                    ReportCard.semester_id == semester.id,
                )
            )
        ).all()
    )
    existing = len(previous_codes)
    await db.execute(
        delete(ReportCard).where(
            ReportCard.school_id == school_id,
            ReportCard.class_id == cls.id,
            ReportCard.semester_id == semester.id,
        )
    )
    await db.flush()
    now = datetime.now(timezone.utc)
    for card in cards:
        card["verify_code"] = previous_codes.get(card["student_id"]) or secrets.token_urlsafe(12)
        db.add(
            ReportCard(
                id=str(uuid.uuid4()),
                school_id=school_id,
                class_id=cls.id,
                semester_id=semester.id,
                student_id=card["student_id"],
                overall_average=card["overall_average"],
                rank=card["rank"],
                class_size=card["class_size"],
                data=card,
                published_by=current_user.id,
                published_at=now,
                verify_code=card["verify_code"],
            )
        )

    student_names = {card["student_id"]: card["student_name"] for card in cards}
    links = (
        await db.execute(
            select(StudentParent.parent_id, StudentParent.student_id).where(
                StudentParent.school_id == school_id,
                StudentParent.student_id.in_(list(student_names) or [""]),
            )
        )
    ).all()
    title = "Bulletin mis a jour" if existing else "Bulletin disponible"
    for parent_id, student_id in links:
        await create_notification(
            db,
            user_id=parent_id,
            title=title,
            content=f"Le bulletin du {semester.name} de {student_names[student_id]} est disponible.",
            type="INFO",
            school_id=school_id,
        )

    await record_audit_event(
        db,
        action="report_cards.published",
        actor=current_user,
        school_id=school_id,
        resource_type="class",
        resource_id=cls.id,
        method=request.method,
        path=request.url.path,
        metadata={"semester_id": semester.id, "count": len(cards), "republished": bool(existing)},
    )
    await db.commit()
    return {"published": len(cards), "republished": bool(existing), "parents_notified": len(links)}


@router.post("/unpublish")
async def unpublish_report_cards(
    payload: PublishRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    cls, semester = await _class_and_semester(db, school_id, payload.class_id, payload.semester_id)
    result = await db.execute(
        delete(ReportCard).where(
            ReportCard.school_id == school_id,
            ReportCard.class_id == cls.id,
            ReportCard.semester_id == semester.id,
        )
    )
    await record_audit_event(
        db,
        action="report_cards.unpublished",
        actor=current_user,
        school_id=school_id,
        resource_type="class",
        resource_id=cls.id,
        method=request.method,
        path=request.url.path,
        metadata={"semester_id": semester.id},
    )
    await db.commit()
    return {"removed": result.rowcount or 0}


async def _visibility_filter(db: AsyncSession, user: User):
    if not user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")
    in_school = ReportCard.school_id == user.school_id
    if user.role in ADMIN_ROLES:
        return in_school
    if user.role == UserRole.teacher:
        taught = select(ClassTeacher.class_id).where(
            ClassTeacher.school_id == user.school_id,
            ClassTeacher.teacher_id == user.id,
        )
        return in_school & ReportCard.class_id.in_(taught)
    if user.role == UserRole.parent:
        children = select(StudentParent.student_id).where(
            StudentParent.school_id == user.school_id,
            StudentParent.parent_id == user.id,
        )
        return in_school & ReportCard.student_id.in_(children)
    raise HTTPException(status_code=403, detail="Not authorized")


def _summary(card: ReportCard) -> dict:
    return {
        "id": card.id,
        "class_id": card.class_id,
        "semester_id": card.semester_id,
        "student_id": card.student_id,
        "student_name": card.data.get("student_name", ""),
        "class_name": card.data.get("class_name"),
        "semester_name": card.data.get("semester_name"),
        "overall_average": card.overall_average,
        "rank": card.rank,
        "class_size": card.class_size,
        "published_at": card.published_at,
    }


@router.get("/", response_model=list[ReportCardSummary])
async def list_report_cards(
    class_id: str | None = Query(None),
    semester_id: str | None = Query(None),
    student_id: str | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ReportCard).where(await _visibility_filter(db, current_user))
    if class_id:
        stmt = stmt.where(ReportCard.class_id == class_id)
    if semester_id:
        stmt = stmt.where(ReportCard.semester_id == semester_id)
    if student_id:
        stmt = stmt.where(ReportCard.student_id == student_id)
    cards = (await db.execute(stmt.order_by(ReportCard.published_at.desc()).limit(500))).scalars().all()
    return [_summary(card) for card in cards]


@router.get("/{report_card_id}", response_model=ReportCardOut)
async def get_report_card(
    report_card_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    card = (
        await db.execute(
            select(ReportCard).where(ReportCard.id == report_card_id, await _visibility_filter(db, current_user))
        )
    ).scalar_one_or_none()
    if not card:
        raise HTTPException(status_code=404, detail="Bulletin introuvable.")
    return {**_summary(card), "data": card.data}


public_router = APIRouter(prefix="/public/report-cards", tags=["Report cards"])


@public_router.get("/{code}")
async def verify_report_card(
    code: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """What the school published for the report card behind a QR code (no account needed)."""
    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(f"report_card_verify:{ip_address}", limit=60, window_seconds=3600)
    if not 8 <= len(code) <= 32:
        raise HTTPException(status_code=404, detail="Bulletin introuvable.")
    await set_report_card_verify_code(db, code)
    card = (await db.execute(select(ReportCard).where(ReportCard.verify_code == code))).scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=404, detail="Bulletin introuvable ou retire par l'etablissement.")
    data = card.data or {}
    return {
        "school_name": data.get("school_name"),
        "student_name": data.get("student_name"),
        "class_name": data.get("class_name"),
        "semester_name": data.get("semester_name"),
        "overall_average": card.overall_average,
        "rank": card.rank,
        "class_size": card.class_size,
        "mention": data.get("mention"),
        "published_at": card.published_at,
    }

