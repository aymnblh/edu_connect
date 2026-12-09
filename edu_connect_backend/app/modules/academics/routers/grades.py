import csv
import io
from collections import defaultdict
from datetime import datetime, timezone

from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.access import (
    assert_scope_allows_course,
    resolve_class_course,
    teacher_course_scope as _teacher_course_scope,
    assert_class_read_access,
    assert_class_write_access,
    assert_parent_linked_to_student,
    assert_student_enrolled_in_class,
)
from app.core.audit import record_audit_event
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import (
    Class,
    ClassCourse,
    ClassMember,
    ClassTemporaryAccess,
    Course,
    Grade,
    School,
    Semester,
    Student,
    StudentParent,
    User,
    UserRole,
)
from app.schemas import GradeApprovalOut, GradeCreate, GradeOut
from app.modules.academics.averages import (
    grade_response,
    grade_score_on_twenty,
    load_grade_coefficients,
    weighted_average_for_grades,
    weighted_averages_by_group,
)
from app.utils.notifications import create_notification

router = APIRouter(prefix="/classes/{class_id}/grades", tags=["Grades"])


_ARABIC_SUBJECT_LABELS = {
    "arabic": "اللغة العربية",
    "arabic language": "اللغة العربية",
    "arabe": "اللغة العربية",
    "langue arabe": "اللغة العربية",
    "mathematics": "الرياضيات",
    "math": "الرياضيات",
    "maths": "الرياضيات",
    "mathematiques": "الرياضيات",
    "mathématiques": "الرياضيات",
    "french": "اللغة الفرنسية",
    "french language": "اللغة الفرنسية",
    "francais": "اللغة الفرنسية",
    "français": "اللغة الفرنسية",
    "english": "اللغة الإنجليزية",
    "english language": "اللغة الإنجليزية",
    "anglais": "اللغة الإنجليزية",
    "physics": "العلوم الفيزيائية",
    "chemistry": "العلوم الفيزيائية",
    "physics/chemistry": "العلوم الفيزيائية",
    "physique": "العلوم الفيزيائية",
    "physique chimie": "العلوم الفيزيائية",
    "physique/chimie": "العلوم الفيزيائية",
    "life sciences": "علوم الطبيعة والحياة",
    "science": "علوم الطبيعة والحياة",
    "sciences": "علوم الطبيعة والحياة",
    "sciences naturelles": "علوم الطبيعة والحياة",
    "svt": "علوم الطبيعة والحياة",
    "history": "التاريخ والجغرافيا",
    "geography": "التاريخ والجغرافيا",
    "history/geography": "التاريخ والجغرافيا",
    "histoire": "التاريخ والجغرافيا",
    "geographie": "التاريخ والجغرافيا",
    "géographie": "التاريخ والجغرافيا",
    "islamic education": "التربية الإسلامية",
    "education islamique": "التربية الإسلامية",
    "islamique": "التربية الإسلامية",
    "pe": "التربية البدنية",
    "sports": "التربية البدنية",
    "sport": "التربية البدنية",
    "education physique": "التربية البدنية",
    "informatique": "الإعلام الآلي",
    "informatics": "الإعلام الآلي",
    "computer science": "الإعلام الآلي",
    "arts": "التربية الفنية",
    "art": "التربية الفنية",
    "education artistique": "التربية الفنية",
    "civic education": "التربية المدنية",
    "education civique": "التربية المدنية",
    "philosophy": "الفلسفة",
    "philosophie": "الفلسفة",
    "economics": "الاقتصاد",
    "economie": "الاقتصاد",
    "économie": "الاقتصاد",
    "law": "القانون",
    "droit": "القانون",
    "accounting": "تسيير محاسبي ومالي",
    "comptabilite": "تسيير محاسبي ومالي",
    "comptabilité": "تسيير محاسبي ومالي",
}


async def _assert_grade_writer(class_id: str, current_user: User, db: AsyncSession) -> Class:
    return await assert_class_write_access(class_id, current_user, db)


def _format_decimal(value: float | None, digits: int = 2) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}".replace(".", ",")


def _format_coefficient(value: float | None) -> str:
    if value is None:
        return "1"
    if float(value).is_integer():
        return str(int(value))
    return _format_decimal(value, 1)


def _normalized_subject(value: str | None) -> str:
    return " ".join((value or "").strip().casefold().split())


def _contains_arabic(value: str) -> bool:
    return any("\u0600" <= char <= "\u06ff" for char in value)


def _arabic_subject_label(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if _contains_arabic(raw):
        return raw.split("(", 1)[0].strip()
    normalized = _normalized_subject(raw)
    return _ARABIC_SUBJECT_LABELS.get(normalized, raw)


def _arabic_semester_label(value: str | None) -> str:
    normalized = _normalized_subject(value)
    if normalized in {"trimester 1", "trimestre 1", "الثلاثي 1"}:
        return "الثلاثي الأول"
    if normalized in {"trimester 2", "trimestre 2", "الثلاثي 2"}:
        return "الثلاثي الثاني"
    if normalized in {"trimester 3", "trimestre 3", "الثلاثي 3"}:
        return "الثلاثي الثالث"
    return value or "الثلاثي"


def _arabic_appreciation(average: float | None) -> str:
    if average is None:
        return ""
    if average >= 16:
        return "نتائج ممتازة واصل(ي)"
    if average >= 14:
        return "نتائج جيدة واصل(ي)"
    if average >= 12:
        return "نتائج فوق المتوسط"
    if average >= 10:
        return "نتائج متوسطة"
    if average >= 8:
        return "نتائج غير كافية"
    return "نتائج ضعيفة"


def _module_key_for_grade(grade: Grade) -> str:
    return f"course:{grade.course_id}" if grade.course_id else f"subject:{_normalized_subject(grade.subject)}"


def _module_keys_for_course(course_id: str | None, subject: str | None) -> set[str]:
    keys = set()
    if course_id:
        keys.add(f"course:{course_id}")
    normalized = _normalized_subject(subject)
    if normalized:
        keys.add(f"subject:{normalized}")
    return keys


def _split_student_name(full_name: str) -> tuple[str, str]:
    parts = full_name.strip().split(" ", 1)
    first_name = parts[0] if parts else ""
    last_name = parts[1] if len(parts) > 1 else ""
    return last_name, first_name


def _school_year_label(value: datetime | None = None) -> str:
    today = value or datetime.now(timezone.utc)
    start_year = today.year if today.month >= 9 else today.year - 1
    return f"{start_year}/{start_year + 1}"


def _grade_value_for_column(grade: Grade, target_max: float) -> str:
    if not grade.max_score or grade.max_score <= 0:
        return _format_decimal(float(grade.score))
    value = (float(grade.score) / float(grade.max_score)) * target_max
    return _format_decimal(value)


@router.post("/", response_model=GradeOut, status_code=201)
async def add_grade(
    class_id: str,
    payload: GradeCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cls = await _assert_grade_writer(class_id, current_user, db)
    student = await assert_student_enrolled_in_class(
        class_id,
        payload.student_id,
        db,
        school_id=cls.school_id,
    )
    course = await resolve_class_course(cls, course_id=payload.course_id, subject=payload.subject, db=db)
    assert_scope_allows_course(await _teacher_course_scope(cls, current_user, db), course)
    grade_data = payload.model_dump(exclude={"student_name"})
    if course:
        grade_data["course_id"] = course.id
        grade_data["subject"] = course.name
    grade = Grade(
        **grade_data,
        student_name=student.full_name,
        class_id=class_id,
        school_id=cls.school_id,
        is_approved=False,
        created_by=current_user.id,
    )
    db.add(grade)
    await db.commit()

    result = await db.execute(
        select(Grade).where(Grade.id == grade.id).options(selectinload(Grade.student))
    )
    saved_grade = result.scalar_one()
    coefficients = await load_grade_coefficients(db, [saved_grade])
    return grade_response(saved_grade, coefficients.get(saved_grade.id, 1.0))


@router.get("/", response_model=list[GradeOut])
async def list_grades(
    class_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cls = await assert_class_read_access(class_id, current_user, db)
    if current_user.role.value in ["principal", "secretary"]:
        stmt = select(Grade).where(Grade.school_id == cls.school_id, Grade.class_id == class_id)
    elif current_user.role.value == "teacher":
        stmt = select(Grade).where(Grade.school_id == cls.school_id, Grade.class_id == class_id)
        scope = await _teacher_course_scope(cls, current_user, db)
        if scope is not None:
            stmt = stmt.where(scope.grade_filter())
    else:
        stmt = (
            select(Grade)
            .join(Student, Student.id == Grade.student_id)
            .join(StudentParent, StudentParent.student_id == Student.id)
            .where(
                Grade.school_id == cls.school_id,
                Grade.class_id == class_id,
                Grade.is_approved == True,
                Student.school_id == cls.school_id,
                StudentParent.school_id == cls.school_id,
                StudentParent.parent_id == current_user.id,
            )
        )

    result = await db.execute(stmt.options(selectinload(Grade.student)).order_by(Grade.date.desc()))
    grades = result.scalars().all()
    coefficients = await load_grade_coefficients(db, grades)
    return [grade_response(grade, coefficients.get(grade.id, 1.0)) for grade in grades]


@router.get("/student/{student_id}", response_model=list[GradeOut])
async def student_grades(
    class_id: str,
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cls = await assert_class_read_access(class_id, current_user, db)
    await assert_student_enrolled_in_class(class_id, student_id, db, school_id=cls.school_id)
    if current_user.role.value == "parent":
        await assert_parent_linked_to_student(student_id, current_user.id, db, school_id=cls.school_id)

    if current_user.role.value in ["principal", "secretary"]:
        stmt = select(Grade).where(
            Grade.school_id == cls.school_id,
            Grade.class_id == class_id,
            Grade.student_id == student_id,
        )
    elif current_user.role.value == "teacher":
        stmt = select(Grade).where(
            Grade.school_id == cls.school_id,
            Grade.class_id == class_id,
            Grade.student_id == student_id,
        )
        scope = await _teacher_course_scope(cls, current_user, db)
        if scope is not None:
            stmt = stmt.where(scope.grade_filter())
    else:
        stmt = select(Grade).join(StudentParent, StudentParent.student_id == Grade.student_id).where(
            Grade.school_id == cls.school_id,
            Grade.class_id == class_id,
            Grade.student_id == student_id,
            Grade.is_approved == True,
            StudentParent.school_id == cls.school_id,
            StudentParent.parent_id == current_user.id,
        )

    result = await db.execute(stmt.options(selectinload(Grade.student)).order_by(Grade.date.desc()))
    grades = result.scalars().all()
    coefficients = await load_grade_coefficients(db, grades)
    return [grade_response(grade, coefficients.get(grade.id, 1.0)) for grade in grades]


class GradeUpdate(BaseModel):
    score: float | None = Field(default=None, ge=0)
    max_score: float | None = Field(default=None, gt=0)
    grade_type: Literal["controle", "tp", "devoir", "examen"] | None = None
    comment: str | None = Field(default=None, max_length=2000)
    guidance: str | None = Field(default=None, max_length=2000)


def _grade_snapshot(grade: Grade) -> dict:
    return {
        "score": grade.score,
        "max_score": grade.max_score,
        "grade_type": grade.grade_type,
        "comment": grade.comment,
        "guidance": getattr(grade, "guidance", None),
    }


async def _grade_for_change(class_id: str, grade_id: str, current_user: User, db: AsyncSession) -> tuple[Class, Grade]:
    """Load a grade the caller may correct.

    Teachers may only change unapproved grades of the subjects they teach in
    the class; school administration may change any grade of its school.
    """
    cls = await _assert_grade_writer(class_id, current_user, db)
    grade = await db.get(Grade, grade_id)
    if not grade or grade.class_id != class_id or grade.school_id != cls.school_id:
        raise HTTPException(status_code=404, detail="Note introuvable.")
    if current_user.role == UserRole.teacher:
        if grade.is_approved:
            raise HTTPException(
                status_code=409,
                detail="Cette note est deja validee : seule l'administration peut la modifier.",
            )
        scope = await _teacher_course_scope(cls, current_user, db)
        if scope is not None and not scope.allows(grade.course_id, grade.subject):
            raise HTTPException(status_code=403, detail="Vous n'enseignez pas cette matiere dans cette classe.")
    return cls, grade


@router.patch("/{grade_id}", response_model=GradeOut)
async def update_grade(
    class_id: str,
    grade_id: str,
    payload: GradeUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cls, grade = await _grade_for_change(class_id, grade_id, current_user, db)
    before = _grade_snapshot(grade)
    changes = payload.model_dump(exclude_unset=True)
    score = changes.get("score", grade.score)
    max_score = changes.get("max_score", grade.max_score)
    if score is None or max_score is None or score > max_score:
        raise HTTPException(status_code=400, detail="La note doit etre comprise entre 0 et la note maximale.")
    for field, value in changes.items():
        if field in ("score", "max_score") and value is None:
            continue
        setattr(grade, field, value)
    await record_audit_event(
        db,
        action="grade.updated",
        actor=current_user,
        school_id=cls.school_id,
        resource_type="grade",
        resource_id=grade.id,
        method=request.method,
        path=request.url.path,
        metadata={"student_id": grade.student_id, "before": before, "after": _grade_snapshot(grade)},
    )
    await db.commit()

    result = await db.execute(select(Grade).where(Grade.id == grade.id).options(selectinload(Grade.student)))
    saved_grade = result.scalar_one()
    coefficients = await load_grade_coefficients(db, [saved_grade])
    return grade_response(saved_grade, coefficients.get(saved_grade.id, 1.0))


@router.delete("/{grade_id}")
async def delete_grade(
    class_id: str,
    grade_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cls, grade = await _grade_for_change(class_id, grade_id, current_user, db)
    await record_audit_event(
        db,
        action="grade.deleted",
        actor=current_user,
        school_id=cls.school_id,
        resource_type="grade",
        resource_id=grade.id,
        method=request.method,
        path=request.url.path,
        metadata={
            "student_id": grade.student_id,
            "subject": grade.subject,
            "was_approved": grade.is_approved,
            **_grade_snapshot(grade),
        },
    )
    await db.delete(grade)
    await db.commit()
    return {"status": "deleted"}


@router.post("/{grade_id}/approve", response_model=GradeApprovalOut)
async def approve_grade(
    class_id: str,
    grade_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only administration can approve final grades")

    grade = await db.get(Grade, grade_id)
    if not grade or grade.class_id != class_id:
        raise HTTPException(status_code=404, detail="Grade not found")
    if grade.school_id != current_user.school_id:
        raise HTTPException(status_code=403, detail="Access denied")

    if not grade.is_approved:
        grade.is_approved = True
        grade.approved_by = current_user.id
        grade.approved_at = datetime.now(timezone.utc)

        parents_res = await db.execute(
            select(User)
            .join(StudentParent, StudentParent.parent_id == User.id)
            .where(
                StudentParent.school_id == grade.school_id,
                StudentParent.student_id == grade.student_id,
                User.school_id == grade.school_id,
            )
        )
        parents = parents_res.scalars().all()
        for parent in parents:
            await create_notification(
                db,
                user_id=parent.id,
                title="Nouvelle note validee",
                content=f"Votre enfant a recu une note de {grade.score}/{grade.max_score} en {grade.subject}.",
                type="SUCCESS",
                school_id=grade.school_id,
            )

    await db.commit()
    return {"status": "approved", "grade_id": grade.id, "is_approved": grade.is_approved}


@router.get("/export/raw")
async def export_grades_raw(
    class_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role.value not in ["principal", "secretary", "teacher"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    cls = await _assert_grade_writer(class_id, current_user, db)
    school_res = await db.execute(select(School).where(School.id == cls.school_id))
    school = school_res.scalar_one_or_none()
    prefix = school.student_id_prefix if school and school.student_id_prefix else ""

    scope = await _teacher_course_scope(cls, current_user, db)
    grades_stmt = select(Grade).where(
        Grade.school_id == cls.school_id,
        Grade.class_id == class_id,
        Grade.is_approved == True,
    )
    if scope is not None:
        grades_stmt = grades_stmt.where(scope.grade_filter())
    grades_res = await db.execute(grades_stmt)
    grades = grades_res.scalars().all()
    coefficients = await load_grade_coefficients(db, grades)

    student_averages = weighted_averages_by_group(
        grades,
        coefficients,
        lambda grade: grade.student_id,
    )
    averages_list = list(student_averages.items())
    averages_list.sort(key=lambda item: item[1], reverse=True)
    rank_map = {sid: i + 1 for i, (sid, _) in enumerate(averages_list)}

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow([
        "ID_Eleve",
        "Nom",
        "Prenom",
        "Matiere",
        "Note",
        "Note_Max",
        "Coefficient",
        "Note_20",
        "Date",
        "Rang",
        "Observation",
    ])

    for grade in grades:
        clean_id = grade.student_id
        if prefix and clean_id.startswith(prefix):
            clean_id = clean_id[len(prefix):]

        name_parts = grade.student_name.split(" ", 1)
        prenom = name_parts[0]
        nom = name_parts[1] if len(name_parts) > 1 else ""

        from app.core.export_safety import csv_safe_cell

        writer.writerow([
            csv_safe_cell(clean_id),
            csv_safe_cell(nom),
            csv_safe_cell(prenom),
            csv_safe_cell(grade.subject),
            grade.score,
            grade.max_score,
            coefficients.get(grade.id, 1.0),
            round(grade_score_on_twenty(grade), 2),
            grade.date.strftime("%Y-%m-%d"),
            rank_map.get(grade.student_id, "-"),
            csv_safe_cell(grade.comment or ""),
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=bulletin_brut_{class_id}.csv"},
    )


@router.get("/export")
async def export_grades(
    class_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role.value not in ["principal", "secretary", "teacher"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    cls = await _assert_grade_writer(class_id, current_user, db)
    school_res = await db.execute(select(School).where(School.id == cls.school_id))
    school = school_res.scalar_one_or_none()

    semester_res = await db.execute(
        select(Semester)
        .where(Semester.school_id == cls.school_id, Semester.is_active == True)
        .order_by(Semester.start_date.desc())
        .limit(1)
    )
    semester = semester_res.scalar_one_or_none()

    students_res = await db.execute(
        select(Student)
        .join(ClassMember, ClassMember.student_id == Student.id)
        .where(
            Student.school_id == cls.school_id,
            ClassMember.school_id == cls.school_id,
            ClassMember.class_id == class_id,
            Student.archived_at.is_(None),
        )
        .order_by(Student.full_name)
    )
    students = students_res.scalars().all()

    courses_res = await db.execute(
        select(ClassCourse, Course, User.full_name.label("teacher_name"))
        .join(Course, Course.id == ClassCourse.course_id)
        .outerjoin(User, User.id == ClassCourse.teacher_id)
        .where(
            ClassCourse.school_id == cls.school_id,
            ClassCourse.class_id == class_id,
            Course.school_id == cls.school_id,
        )
        .order_by(Course.name)
    )
    modules: list[dict[str, object]] = []
    seen_courses: set[str] = set()
    scope = await _teacher_course_scope(cls, current_user, db)
    for class_course, course, teacher_name in courses_res.all():
        if course.id in seen_courses:
            continue
        if scope is not None and not scope.allows(course.id, course.name):
            continue
        seen_courses.add(course.id)
        modules.append(
            {
                "course_id": course.id,
                "subject": course.name,
                "teacher_name": teacher_name or "",
                "coefficient": class_course.coefficient or course.coefficient or 1.0,
            }
        )

    grades_stmt = select(Grade).where(
        Grade.school_id == cls.school_id,
        Grade.class_id == class_id,
        Grade.is_approved == True,
    )
    if scope is not None:
        grades_stmt = grades_stmt.where(scope.grade_filter())
    grades_res = await db.execute(grades_stmt.order_by(Grade.student_name, Grade.subject, Grade.date))
    grades = grades_res.scalars().all()
    coefficients = await load_grade_coefficients(db, grades)

    if not modules:
        seen_subjects: set[str] = set()
        for grade in grades:
            normalized = _normalized_subject(grade.subject)
            if not normalized or normalized in seen_subjects:
                continue
            seen_subjects.add(normalized)
            modules.append(
                {
                    "course_id": grade.course_id,
                    "subject": grade.subject or "",
                    "teacher_name": "",
                    "coefficient": coefficients.get(grade.id, 1.0),
                }
            )

    grades_by_student_module: dict[tuple[str, str], list[Grade]] = defaultdict(list)
    for grade in grades:
        grades_by_student_module[(grade.student_id, _module_key_for_grade(grade))].append(grade)

    grades_by_student: dict[str, list[Grade]] = defaultdict(list)
    for grade in grades:
        grades_by_student[grade.student_id].append(grade)

    averages = {
        student_id: weighted_average_for_grades(student_grades, coefficients)
        for student_id, student_grades in grades_by_student.items()
    }
    ranked = sorted(
        [(student_id, average) for student_id, average in averages.items() if average is not None],
        key=lambda item: item[1],
        reverse=True,
    )
    rank_map = {student_id: index + 1 for index, (student_id, _) in enumerate(ranked)}

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        [
            "السنة الدراسية",
            "الثلاثي",
            "المؤسسة",
            "القسم",
            "رقم التلميذ",
            "لقب واسم التلميذ(ة)",
            "تاريخ الازدياد",
            "المواد",
            "لقب الأستاذ(ة)",
            "الفرض الأول /20",
            "الفرض الثاني /20",
            "الاختبار /40",
            "نقاط أخرى",
            "معدل المادة /20",
            "المعامل",
            "المعدل x المعامل",
            "المعدل العام /20",
            "مجموع النقاط",
            "مجموع المعاملات",
            "الرتبة",
            "التقييم",
            "الملاحظات",
        ]
    )

    year_label = _school_year_label(semester.start_date if semester else None)
    semester_label = _arabic_semester_label(semester.name if semester else None)
    school_name = school.name if school else ""

    for student in students:
        student_average = averages.get(student.id)
        student_appreciation = _arabic_appreciation(student_average)
        ranked_modules: list[tuple[float, float]] = []

        module_rows = []
        for module in modules:
            raw_subject = str(module["subject"])
            subject = _arabic_subject_label(raw_subject)
            course_id = module["course_id"]
            coefficient = float(module["coefficient"] or 1.0)
            module_grades: list[Grade] = []
            for key in _module_keys_for_course(str(course_id) if course_id else None, raw_subject):
                module_grades.extend(grades_by_student_module.get((student.id, key), []))
            module_grades = sorted({grade.id: grade for grade in module_grades}.values(), key=lambda grade: grade.date)

            controls: list[str] = []
            compositions: list[str] = []
            other_notes: list[str] = []
            comments: list[str] = []
            for grade in module_grades:
                if grade.comment:
                    comments.append(grade.comment)
                if grade.max_score and grade.max_score > 20:
                    compositions.append(_grade_value_for_column(grade, 40))
                elif len(controls) < 2:
                    controls.append(_grade_value_for_column(grade, 20))
                else:
                    other_notes.append(f"{_format_decimal(grade.score)}/{_format_decimal(grade.max_score, 0)}")

            module_average = None
            points = None
            if module_grades:
                from app.modules.academics.averages import module_average_from_grades
                module_average = module_average_from_grades(module_grades)
                points = module_average * coefficient if module_average is not None else None
                if points is not None:
                    ranked_modules.append((points, coefficient))

            module_rows.append(
                {
                    "subject": subject,
                    "teacher_name": str(module["teacher_name"]),
                    "coefficient": coefficient,
                    "controle_1": controls[0] if len(controls) > 0 else "",
                    "controle_2": controls[1] if len(controls) > 1 else "",
                    "composition": compositions[0] if compositions else "",
                    "other_notes": " | ".join(other_notes + compositions[1:]),
                    "module_average": module_average,
                    "points": points,
                    "comments": " | ".join(dict.fromkeys(comments)),
                }
            )

        total_points = sum(points for points, _ in ranked_modules)
        total_coefficients = sum(coefficient for _, coefficient in ranked_modules)

        from app.core.export_safety import csv_safe_cell

        for row in module_rows:
            writer.writerow(
                [
                    csv_safe_cell(year_label),
                    csv_safe_cell(semester_label),
                    csv_safe_cell(school_name),
                    csv_safe_cell(cls.name),
                    csv_safe_cell(student.student_id or student.id),
                    csv_safe_cell(student.full_name),
                    "",
                    csv_safe_cell(row["subject"]),
                    csv_safe_cell(row["teacher_name"]),
                    csv_safe_cell(row["controle_1"]),
                    csv_safe_cell(row["controle_2"]),
                    csv_safe_cell(row["composition"]),
                    csv_safe_cell(row["other_notes"]),
                    _format_decimal(row["module_average"]),  # type: ignore[arg-type]
                    _format_coefficient(row["coefficient"]),  # type: ignore[arg-type]
                    _format_decimal(row["points"]),  # type: ignore[arg-type]
                    _format_decimal(student_average),
                    _format_decimal(total_points),
                    _format_coefficient(total_coefficients) if total_coefficients else "",
                    rank_map.get(student.id, ""),
                    csv_safe_cell(student_appreciation),
                    csv_safe_cell(row["comments"]),
                ]
            )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8-sig")]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=kashf_nokat_ar_{class_id}.csv"},
    )


def _ministry_term_code(semester: Semester | None) -> str:
    if not semester:
        now = datetime.now(timezone.utc)
        year = now.year if now.month >= 9 else now.year - 1
        return f"{year}1"
    year_str = (semester.academic_year or "").split("-", 1)[0].split("/", 1)[0].strip()
    if not year_str.isdigit():
        dt = semester.start_date
        year_str = str(dt.year if dt.month >= 9 else dt.year - 1)
    norm_name = _normalized_subject(semester.name)
    term_num = "1"
    if "2" in norm_name or "deux" in norm_name or "ثاني" in norm_name:
        term_num = "2"
    elif "3" in norm_name or "trois" in norm_name or "ثالث" in norm_name:
        term_num = "3"
    return f"{year_str}{term_num}"


def _ministry_academic_year(semester: Semester | None, cls: Class) -> str:
    raw = (semester.academic_year if semester and semester.academic_year else cls.academic_year) or ""
    if raw:
        return raw.replace("/", "-")
    dt = semester.start_date if semester else datetime.now(timezone.utc)
    start_year = dt.year if dt.month >= 9 else dt.year - 1
    return f"{start_year}-{start_year + 1}"


async def build_ministry_block_for_class_course(
    db: AsyncSession,
    *,
    cls: Class,
    course: Course | None,
    subject_label: str,
    semester: Semester | None,
    approved_only: bool = False,
    scope=None,
) -> "MinistryExportBlock":
    from app.modules.reports.ministry_sync import MinistryExportBlock, MinistryExportRow

    school = await db.get(School, cls.school_id)
    tenant_cfg = (school.tenant_config or {}) if school else {}
    official_docs = tenant_cfg.get("official_docs") or {}

    directorate = (official_docs.get("education_directorate") or "").strip()
    if directorate and not directorate.startswith("مديرية"):
        directorate = f"مديرية التربية ل{directorate}"
    elif not directorate:
        directorate = "مديرية التربية"

    students_res = await db.execute(
        select(Student)
        .join(ClassMember, ClassMember.student_id == Student.id)
        .where(
            Student.school_id == cls.school_id,
            ClassMember.school_id == cls.school_id,
            ClassMember.class_id == cls.id,
            Student.archived_at.is_(None),
        )
        .order_by(Student.full_name)
    )
    students = list(students_res.scalars().all())

    grades_stmt = select(Grade).where(
        Grade.school_id == cls.school_id,
        Grade.class_id == cls.id,
    )
    if approved_only:
        grades_stmt = grades_stmt.where(Grade.is_approved.is_(True))
    if scope is not None:
        grades_stmt = grades_stmt.where(scope.grade_filter())
    if course:
        grades_stmt = grades_stmt.where(
            or_(
                Grade.course_id == course.id,
                func.lower(Grade.subject) == course.name.strip().lower(),
            )
        )
    elif subject_label:
        grades_stmt = grades_stmt.where(func.lower(Grade.subject) == subject_label.strip().lower())
    if semester:
        from datetime import time, timedelta
        period_start = datetime.combine(semester.start_date.date(), time.min, tzinfo=timezone.utc)
        period_end = datetime.combine(semester.end_date.date() + timedelta(days=1), time.min, tzinfo=timezone.utc)
        grades_stmt = grades_stmt.where(Grade.date >= period_start, Grade.date < period_end)

    grades = list((await db.execute(grades_stmt.order_by(Grade.date.asc()))).scalars().all())
    by_student: dict[str, list[Grade]] = defaultdict(list)
    for g in grades:
        by_student[g.student_id].append(g)

    has_tp_grade = any(getattr(g, "grade_type", None) == "tp" for g in grades)
    include_tp = bool(getattr(course, "has_tp", False)) or has_tp_grade

    rows: list[MinistryExportRow] = []
    for st in students:
        st_grades = by_student.get(st.id, [])
        buckets: dict[str, list[float]] = defaultdict(list)
        untyped: list[float] = []
        obs_parts: list[str] = []
        cons_parts: list[str] = []
        for g in st_grades:
            s20 = round(grade_score_on_twenty(g), 2)
            if g.comment:
                obs_parts.append(g.comment.strip())
            if getattr(g, "guidance", None):
                cons_parts.append(str(g.guidance).strip())
            if g.grade_type in {"controle", "tp", "devoir", "examen"}:
                buckets[g.grade_type].append(s20)
            elif g.max_score and g.max_score > 20:
                buckets["examen"].append(s20)
            else:
                untyped.append(s20)
        for s20 in untyped:
            if not buckets["controle"]:
                buckets["controle"].append(s20)
            else:
                buckets["devoir"].append(s20)

        def _mean_or_none(vals: list[float]) -> float | None:
            return round(sum(vals) / len(vals), 2) if vals else None

        last_name, first_name = _split_student_name(st.full_name)
        if not last_name:
            last_name, first_name = first_name, ""

        rows.append(
            MinistryExportRow(
                matricule=(getattr(st, "matricule", None) or st.student_id or ""),
                nom=last_name,
                prenom=first_name,
                date_n=st.date_of_birth.isoformat() if getattr(st, "date_of_birth", None) else "",
                c01=_mean_or_none(buckets["controle"]),
                c02=_mean_or_none(buckets["tp"]) if include_tp else None,
                c03=_mean_or_none(buckets["devoir"]),
                c09=_mean_or_none(buckets["examen"]),
                obs=" | ".join(dict.fromkeys(p for p in obs_parts if p)),
                cons=" | ".join(dict.fromkeys(p for p in cons_parts if p)),
            )
        )

    return MinistryExportBlock(
        directorate=directorate,
        school_name=school.name if school else "",
        semester_label=_arabic_semester_label(semester.name if semester else None),
        academic_year=_ministry_academic_year(semester, cls),
        class_name=cls.name,
        subject_name=_arabic_subject_label(course.name if course else subject_label),
        class_code=(getattr(cls, "ministry_code", None) or cls.join_code or ""),
        term_code=_ministry_term_code(semester),
        subject_code=(course.code if course and course.code else ""),
        school_code=str(tenant_cfg.get("ministry_school_code") or ""),
        include_tp=include_tp,
        rows=rows,
    )


@router.get("/export-ministry")
async def export_grades_ministry(
    class_id: str,
    course_id: str | None = Query(default=None),
    semester_id: str | None = Query(default=None),
    format: Literal["xlsx", "csv"] = Query(default="xlsx"),
    approved_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export class grades in the official Ministry 'وثيقة حجز النقاط' Excel (.xlsx) or CSV format."""
    if current_user.role.value not in ["principal", "secretary", "teacher"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    cls = await _assert_grade_writer(class_id, current_user, db)
    scope = await _teacher_course_scope(cls, current_user, db)

    course: Course | None = None
    if course_id:
        course = await db.get(Course, course_id)
        if not course or course.school_id != cls.school_id:
            raise HTTPException(status_code=404, detail="Matiere introuvable.")
        assert_scope_allows_course(scope, course)
    else:
        cc_res = await db.execute(
            select(Course)
            .join(ClassCourse, ClassCourse.course_id == Course.id)
            .where(ClassCourse.school_id == cls.school_id, ClassCourse.class_id == cls.id)
            .order_by(Course.name)
        )
        for cand in cc_res.scalars().all():
            if scope is None or scope.allows(cand.id, cand.name):
                course = cand
                break
        if course is None and scope is not None and not (cls.subject and scope.allows(None, cls.subject)):
            raise HTTPException(
                status_code=403,
                detail="Vous n'enseignez aucune matiere dans cette classe.",
            )

    if semester_id:
        semester = await db.get(Semester, semester_id)
        if not semester or semester.school_id != cls.school_id:
            raise HTTPException(status_code=404, detail="Trimestre introuvable.")
    else:
        semester = (
            await db.execute(
                select(Semester)
                .where(Semester.school_id == cls.school_id, Semester.is_active.is_(True))
                .order_by(Semester.start_date.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

    block = await build_ministry_block_for_class_course(
        db,
        cls=cls,
        course=course,
        subject_label=course.name if course else (cls.subject or ""),
        semester=semester,
        approved_only=approved_only,
        scope=scope,
    )

    from app.modules.reports.ministry_sync import (
        build_ministry_grade_sheet_csv,
        build_ministry_grade_sheet_xlsx,
    )

    if format == "csv":
        payload_bytes = build_ministry_grade_sheet_csv([block])
        return Response(
            content=payload_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="ministry_notes_{class_id}.csv"'},
        )

    payload_bytes = build_ministry_grade_sheet_xlsx([block])
    return Response(
        content=payload_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="ministry_notes_{class_id}.xlsx"'},
    )
