"""Student lifecycle, CSV import, PIN, and parent-linking admin endpoints."""
import csv
import io
import math
import secrets
import string
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.malware_scan import scan_upload
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import (
    Class,
    ClassMember,
    Course,
    Grade,
    PendingLink,
    RefreshToken,
    School,
    Student,
    StudentParent,
    User,
)
from app.modules.schools.excel_import import parse_flexible_date, read_xlsx_rows
from app.schemas import (
    ParentLinkAuditOut,
    StudentAdminOut,
    StudentCreate,
    StudentRegeneratePin,
    StudentUpdate,
    TokenGenerationRequest,
)
from app.utils.notifications import create_notification

from .admin_shared import (
    ALLOWED_STUDENT_ARCHIVE_REASONS,
    ArchiveStudentRequest,
    STUDENT_IMPORT_MAX_ROWS,
    StudentParentOut,
    _birth_date_from_csv_row,
    _birth_place_from_csv_row,
    _class_name_from_csv_row,
    _matricule_from_csv_row,
    _student_name_from_csv_row,
    is_valid_matricule,
)

router = APIRouter()


@router.get("/students", response_model=list[StudentAdminOut])
async def list_students(
    include_archived: bool = False,
    limit: int = 500,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Admin: list students in the school."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can list all students")
    if not current_user.school_id:
        return []
    safe_limit = max(1, min(limit, 2000))
    safe_offset = max(0, offset)
    stmt = select(Student).where(Student.school_id == current_user.school_id)
    if not include_archived:
        stmt = stmt.where(Student.archived_at.is_(None))
    result = await db.execute(
        stmt.order_by(Student.full_name).limit(safe_limit).offset(safe_offset)
    )
    return result.scalars().all()


@router.post("/students", response_model=StudentAdminOut, status_code=201)
async def create_admin_student(
    payload: StudentCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Admin: create a single student with optional birth info and class enrollment."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can create students")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    clean_name = " ".join(payload.full_name.strip().split())
    if not clean_name:
        raise HTTPException(status_code=422, detail="Le nom de l'eleve est requis.")

    school = await db.get(School, current_user.school_id)
    prefix = school.student_id_prefix if school and school.student_id_prefix else ""
    current_year_suffix = str(datetime.now().year)[2:]
    used_codes = {
        code
        for code in (
            await db.execute(
                select(Student.student_id).where(
                    Student.school_id == current_user.school_id,
                    Student.student_id.is_not(None),
                )
            )
        ).scalars().all()
        if code
    }
    serial = len(used_codes) + 1
    while True:
        student_id_code = f"{prefix}{current_year_suffix}-{serial:03d}"
        if student_id_code not in used_codes:
            break
        serial += 1

    student = Student(
        id=str(uuid.uuid4()),
        school_id=current_user.school_id,
        full_name=clean_name,
        student_id=student_id_code,
        matricule=(payload.matricule or "").strip() or None,
        linking_pin=f"{secrets.randbelow(1_000_000):06d}",
        date_of_birth=payload.date_of_birth,
        place_of_birth=(payload.place_of_birth or "").strip() or None,
    )
    db.add(student)
    await db.flush()

    if payload.class_id:
        cls = await db.get(Class, payload.class_id)
        if not cls or cls.school_id != current_user.school_id:
            raise HTTPException(status_code=404, detail="Classe introuvable.")
        db.add(ClassMember(school_id=current_user.school_id, class_id=cls.id, student_id=student.id))

    await record_audit_event(
        db,
        action="student.created",
        actor=current_user,
        school_id=current_user.school_id,
        resource_type="student",
        resource_id=student.id,
        method=request.method,
        path=request.url.path,
        metadata={"class_id": payload.class_id},
    )
    await db.commit()
    await db.refresh(student)
    return student


@router.patch("/students/{student_id}", response_model=StudentAdminOut)
async def update_admin_student(
    student_id: str,
    payload: StudentUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Admin: update a student's name, birth date, or birth place."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can update students")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    student = await db.get(Student, student_id)
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")

    changes = payload.model_dump(exclude_unset=True)
    if "full_name" in changes and changes["full_name"] is not None:
        cleaned = " ".join(changes["full_name"].strip().split())
        if not cleaned:
            raise HTTPException(status_code=422, detail="Le nom de l'eleve ne peut pas etre vide.")
        student.full_name = cleaned
    if "matricule" in changes:
        student.matricule = (changes["matricule"] or "").strip() or None
    if "date_of_birth" in changes:
        student.date_of_birth = changes["date_of_birth"]
    if "place_of_birth" in changes:
        student.place_of_birth = (changes["place_of_birth"] or "").strip() or None

    await record_audit_event(
        db,
        action="student.updated",
        actor=current_user,
        school_id=current_user.school_id,
        resource_type="student",
        resource_id=student.id,
        method=request.method,
        path=request.url.path,
        metadata={"fields": sorted(changes.keys())},
    )
    await db.commit()
    await db.refresh(student)
    return student


@router.post("/students/{student_id}/archive")
async def archive_student(
    student_id: str,
    payload: ArchiveStudentRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Archive a student for graduation/transfer without deleting academic records."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can archive students")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    reason = payload.reason.strip().lower()
    if reason not in ALLOWED_STUDENT_ARCHIVE_REASONS:
        raise HTTPException(status_code=400, detail="Archive reason must be graduated, transferred, or other.")

    student = await db.get(Student, student_id)
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.archived_at:
        return {
            "status": "already_archived",
            "archived_at": student.archived_at,
            "archive_reason": student.archive_reason,
        }

    now = datetime.now(timezone.utc)
    student.archived_at = now
    student.archive_reason = reason
    student.archived_by = current_user.id
    student.linking_pin = None

    await db.execute(
        update(PendingLink)
        .where(
            PendingLink.student_id == student.id,
            PendingLink.school_id == student.school_id,
            PendingLink.status == "pending",
        )
        .values(status="revoked", revoked_at=now)
    )
    await record_audit_event(
        db,
        action="student.archived",
        actor=current_user,
        school_id=student.school_id,
        resource_type="student",
        resource_id=student.id,
        method=request.method,
        path=request.url.path,
        metadata={"reason": reason},
    )
    await db.commit()
    return {"status": "success", "archived_at": now, "archive_reason": reason}


@router.post("/students/{student_id}/restore")
async def restore_student_archive(
    student_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Restore an archived student when an archive was applied in error."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can restore students")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    student = await db.get(Student, student_id)
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    if not student.archived_at:
        return {"status": "already_active"}

    previous_reason = student.archive_reason
    student.archived_at = None
    student.archive_reason = None
    student.archived_by = None
    await record_audit_event(
        db,
        action="student.archive_restored",
        actor=current_user,
        school_id=student.school_id,
        resource_type="student",
        resource_id=student.id,
        method=request.method,
        path=request.url.path,
        metadata={"previous_reason": previous_reason},
    )
    await db.commit()
    return {"status": "success"}


@router.post("/import/students")
async def import_students(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Import students from a CSV or Excel (.xlsx) file.
    Expected columns: full_name, or prenom + nom; optional classe, date_naissance, lieu_naissance.
    """
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can import data")
    
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    # Fetch school to get prefix
    school = await db.get(School, current_user.school_id)
    prefix = school.student_id_prefix if school and school.student_id_prefix else ""

    content = await file.read(settings.media_max_upload_bytes + 1)
    if len(content) > settings.media_max_upload_bytes:
        raise HTTPException(status_code=413, detail="File is too large.")
    filename_lower = (file.filename or "").lower()
    is_xlsx = filename_lower.endswith(".xlsx") or content[:4] == b"PK\x03\x04"
    await scan_upload(
        content,
        filename=file.filename,
        content_type=file.content_type or (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if is_xlsx else "text/csv"
        ),
    )

    if is_xlsx:
        try:
            rows = read_xlsx_rows(content, max_rows=STUDENT_IMPORT_MAX_ROWS)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        try:
            decoded = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise HTTPException(status_code=400, detail="Le fichier CSV doit etre encode en UTF-8.")
        try:
            dialect = csv.Sniffer().sniff(decoded[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.DictReader(io.StringIO(decoded), dialect=dialect))
        if len(rows) > STUDENT_IMPORT_MAX_ROWS:
            raise HTTPException(
                status_code=400,
                detail=f"Au plus {STUDENT_IMPORT_MAX_ROWS} eleves par fichier.",
            )

    current_year_suffix = str(datetime.now().year)[2:]
    existing_students = (
        await db.execute(
            select(Student).where(Student.school_id == current_user.school_id)
        )
    ).scalars().all()
    used_codes: set[str] = {s.student_id for s in existing_students if s.student_id}
    existing_by_matricule: dict[str, Student] = {
        s.matricule.strip(): s for s in existing_students if s.matricule and s.matricule.strip()
    }
    existing_memberships: set[tuple[str, str]] = {
        (cid, sid)
        for cid, sid in (
            await db.execute(
                select(ClassMember.class_id, ClassMember.student_id).where(
                    ClassMember.school_id == current_user.school_id
                )
            )
        ).all()
    }
    existing_count = len(used_codes)
    import_count = 0
    updated_count = 0
    skipped_count = 0
    assigned_count = 0
    unknown_classes: set[str] = set()
    invalid_matricules: list[str] = []
    classes_by_name = {
        name.strip().lower(): class_id
        for class_id, name in (
            await db.execute(select(Class.id, Class.name).where(Class.school_id == current_user.school_id))
        ).all()
    }
    for row in rows:
        name = _student_name_from_csv_row(row)
        if name:
            birth_date = parse_flexible_date(_birth_date_from_csv_row(row))
            birth_place = _birth_place_from_csv_row(row) or None
            raw_matricule = _matricule_from_csv_row(row) or None
            matricule_val: str | None = None
            if raw_matricule:
                if is_valid_matricule(raw_matricule):
                    matricule_val = raw_matricule
                else:
                    invalid_matricules.append(f"{name} ({raw_matricule})")

            existing_student = existing_by_matricule.get(matricule_val) if matricule_val else None
            if existing_student is not None:
                student = existing_student
                changed = False
                if birth_date and not student.date_of_birth:
                    student.date_of_birth = birth_date
                    changed = True
                if birth_place and not student.place_of_birth:
                    student.place_of_birth = birth_place
                    changed = True
                if changed:
                    updated_count += 1
                else:
                    skipped_count += 1
            else:
                # Generate Unique Human-Readable Student ID
                serial = existing_count + import_count + 1
                while True:
                    student_id_code = f"{prefix}{current_year_suffix}-{serial:03d}"
                    if student_id_code not in used_codes:
                        used_codes.add(student_id_code)
                        break
                    serial += 1

                # Generate 6-digit random PIN
                pin = f"{secrets.randbelow(1_000_000):06d}"

                student = Student(
                    id=str(uuid.uuid4()),
                    full_name=name,
                    school_id=current_user.school_id,
                    student_id=student_id_code,
                    matricule=matricule_val,
                    linking_pin=pin,
                    date_of_birth=birth_date,
                    place_of_birth=birth_place,
                )
                db.add(student)
                if matricule_val:
                    existing_by_matricule[matricule_val] = student
                import_count += 1

            class_name = _class_name_from_csv_row(row)
            if class_name:
                class_id = classes_by_name.get(class_name.lower())
                if class_id:
                    if (class_id, student.id) not in existing_memberships:
                        db.add(ClassMember(school_id=current_user.school_id, class_id=class_id, student_id=student.id))
                        existing_memberships.add((class_id, student.id))
                        assigned_count += 1
                else:
                    unknown_classes.add(class_name)
        else:
            skipped_count += 1

    # Lock the prefix after the first mass import
    if import_count > 0 and school and not school.prefix_locked:
        school.prefix_locked = True

    await db.commit()
    return {
        "status": "success",
        "imported": import_count,
        "updated": updated_count,
        "skipped": skipped_count,
        "assigned": assigned_count,
        "unknown_classes": sorted(unknown_classes),
        "invalid_matricules": invalid_matricules[:20],
    }


@router.post("/import/ministry-sheet")
async def import_ministry_sheet(
    request: Request,
    import_grades: bool = Query(default=True),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Import classes, students (with 16-digit matricule), subject TP flags and optional grades
    from an official Ministry 'وثيقة حجز النقاط' (.csv or .xlsx) file.
    """
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can import data")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    school_id = current_user.school_id
    content = await file.read(settings.media_max_upload_bytes + 1)
    if len(content) > settings.media_max_upload_bytes:
        raise HTTPException(status_code=413, detail="File is too large.")
    lower = (file.filename or "").lower()
    is_xlsx = lower.endswith(".xlsx") or content[:4] == b"PK\x03\x04"
    await scan_upload(
        content,
        filename=file.filename,
        content_type=file.content_type
        or (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if is_xlsx
            else "text/csv"
        ),
    )

    from app.modules.reports.ministry_sync import parse_ministry_grade_sheet

    try:
        blocks = parse_ministry_grade_sheet(content, file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not blocks:
        raise HTTPException(status_code=400, detail="Aucun bloc 'وثيقة حجز النقاط' detecte dans ce fichier.")

    school = await db.get(School, school_id)
    prefix = school.student_id_prefix if school and school.student_id_prefix else ""
    current_year_suffix = str(datetime.now().year)[2:]

    existing_students = (
        await db.execute(select(Student).where(Student.school_id == school_id))
    ).scalars().all()
    used_codes = {s.student_id for s in existing_students if s.student_id}
    by_matricule = {s.matricule.strip(): s for s in existing_students if getattr(s, "matricule", None)}
    by_name_dob = {
        (" ".join(s.full_name.split()).casefold(), s.date_of_birth): s
        for s in existing_students
    }

    existing_classes = (
        await db.execute(select(Class).where(Class.school_id == school_id))
    ).scalars().all()
    classes_by_code = {c.ministry_code.strip(): c for c in existing_classes if getattr(c, "ministry_code", None)}
    classes_by_name = {" ".join(c.name.split()).casefold(): c for c in existing_classes}

    existing_courses = (
        await db.execute(select(Course).where(Course.school_id == school_id))
    ).scalars().all()
    courses_by_code = {c.code.strip(): c for c in existing_courses if c.code}
    courses_by_name = {" ".join(c.name.split()).casefold(): c for c in existing_courses}

    existing_memberships = {
        (cid, sid)
        for cid, sid in (
            await db.execute(select(ClassMember.class_id, ClassMember.student_id).where(ClassMember.school_id == school_id))
        ).all()
    }

    classes_created = 0
    students_created = 0
    students_updated = 0
    grades_imported = 0

    for block in blocks:
        if school:
            cfg = dict(school.tenant_config or {})
            changed_cfg = False
            if block.school_code and not cfg.get("ministry_school_code"):
                cfg["ministry_school_code"] = block.school_code
                changed_cfg = True
            if block.directorate:
                docs_cfg = dict(cfg.get("official_docs") or {})
                if not docs_cfg.get("education_directorate"):
                    docs_cfg["education_directorate"] = block.directorate
                    cfg["official_docs"] = docs_cfg
                    changed_cfg = True
            if changed_cfg:
                school.tenant_config = cfg

        # Resolve or create Class
        cls = (classes_by_code.get(block.class_code) if block.class_code else None) or classes_by_name.get(
            " ".join(block.class_label.split()).casefold()
        )
        if cls is None:
            join_code = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
            cls = Class(
                id=str(uuid.uuid4()),
                school_id=school_id,
                name=block.class_label or block.class_code,
                subject=block.subject_label or None,
                join_code=join_code,
                ministry_code=block.class_code or None,
                academic_year=block.academic_year or None,
            )
            db.add(cls)
            await db.flush()
            if cls.ministry_code:
                classes_by_code[cls.ministry_code] = cls
            classes_by_name[" ".join(cls.name.split()).casefold()] = cls
            classes_created += 1
        elif block.class_code and not getattr(cls, "ministry_code", None):
            cls.ministry_code = block.class_code
            classes_by_code[block.class_code] = cls

        # Resolve or create Course
        course: Course | None = None
        if block.subject_code or block.subject_label:
            norm_sub = " ".join(block.subject_label.split()).casefold()
            course = (courses_by_code.get(block.subject_code) if block.subject_code else None) or courses_by_name.get(norm_sub)
            if course is None and block.subject_label:
                course = Course(
                    id=str(uuid.uuid4()),
                    school_id=school_id,
                    name=block.subject_label,
                    code=block.subject_code or None,
                    has_tp=block.has_tp,
                )
                db.add(course)
                await db.flush()
                if course.code:
                    courses_by_code[course.code] = course
                courses_by_name[norm_sub] = course
            elif course is not None:
                if block.subject_code and not course.code:
                    course.code = block.subject_code
                if block.has_tp and not course.has_tp:
                    course.has_tp = True

        # Resolve or create Students & optional Grades
        for row in block.rows:
            mat = row.matricule.strip()
            full_name = " ".join(p for p in [row.prenom, row.nom] if p).strip() or " ".join(p for p in [row.nom, row.prenom] if p).strip()
            alt_name = " ".join(p for p in [row.nom, row.prenom] if p).strip()

            student = by_matricule.get(mat) if mat else None
            if student is None and row.date_of_birth is not None:
                student = by_name_dob.get((full_name.casefold(), row.date_of_birth)) or by_name_dob.get(
                    (alt_name.casefold(), row.date_of_birth)
                )

            if student is None:
                serial = len(used_codes) + 1
                while True:
                    student_id_code = f"{prefix}{current_year_suffix}-{serial:03d}"
                    if student_id_code not in used_codes:
                        used_codes.add(student_id_code)
                        break
                    serial += 1
                student = Student(
                    id=str(uuid.uuid4()),
                    school_id=school_id,
                    full_name=alt_name or full_name,
                    student_id=student_id_code,
                    matricule=mat or None,
                    linking_pin=f"{secrets.randbelow(1_000_000):06d}",
                    date_of_birth=row.date_of_birth,
                )
                db.add(student)
                await db.flush()
                if mat:
                    by_matricule[mat] = student
                students_created += 1
            else:
                changed = False
                if mat and not getattr(student, "matricule", None):
                    student.matricule = mat
                    by_matricule[mat] = student
                    changed = True
                if row.date_of_birth and not student.date_of_birth:
                    student.date_of_birth = row.date_of_birth
                    changed = True
                if changed:
                    students_updated += 1

            if (cls.id, student.id) not in existing_memberships:
                db.add(ClassMember(school_id=school_id, class_id=cls.id, student_id=student.id))
                existing_memberships.add((cls.id, student.id))

            if import_grades:
                grade_items = [
                    ("controle", row.c01),
                    ("tp", row.c02),
                    ("devoir", row.c03),
                    ("examen", row.c09),
                ]
                for gtype, val in grade_items:
                    if val is None or not math.isfinite(val) or val < 0 or val > 20:
                        continue
                    db.add(
                        Grade(
                            id=str(uuid.uuid4()),
                            school_id=school_id,
                            class_id=cls.id,
                            student_id=student.id,
                            student_name=student.full_name,
                            course_id=course.id if course else None,
                            subject=course.name if course else (block.subject_label or "Matiere"),
                            score=val,
                            max_score=20.0,
                            grade_type=gtype,
                            comment=row.obs or None,
                            guidance=row.cons or None,
                            is_approved=False,
                            created_by=current_user.id,
                        )
                    )
                    grades_imported += 1

    await record_audit_event(
        db,
        action="ministry_sheet.imported",
        actor=current_user,
        school_id=school_id,
        resource_type="school",
        resource_id=school_id,
        method=request.method,
        path=request.url.path,
        metadata={
            "blocks": len(blocks),
            "classes_created": classes_created,
            "students_created": students_created,
            "students_updated": students_updated,
            "grades_imported": grades_imported,
        },
    )
    await db.commit()
    return {
        "status": "success",
        "blocks": len(blocks),
        "classes_created": classes_created,
        "students_created": students_created,
        "students_updated": students_updated,
        "grades_imported": grades_imported,
    }


@router.post("/students/{student_id}/regenerate-pin")
async def regenerate_pin(
    student_id: str,
    payload: StudentRegeneratePin = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Only admins can regenerate PINs")
    
    student = await db.get(Student, student_id)
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.archived_at:
        raise HTTPException(status_code=400, detail="Archived students cannot receive new linking PINs")
        
    pin = f"{secrets.randbelow(1_000_000):06d}"
    student.linking_pin = pin
    
    if payload and payload.notify:
        parent_rows = await db.execute(
            select(StudentParent.parent_id).where(
                StudentParent.student_id == student.id,
                StudentParent.school_id == current_user.school_id,
            )
        )
        for parent_id in parent_rows.scalars().all():
            await create_notification(
                db,
                user_id=parent_id,
                title="Nouveau code de liaison",
                content=f"Un nouveau PIN a été généré pour {student.full_name}: {pin}",
                type="LINKING_PIN",
                school_id=current_user.school_id,
            )
        
    await db.commit()
    
    return {"status": "success", "new_pin": pin, "notified": payload.notify if payload else False}


@router.post("/students/{student_id}/generate-link-tokens")
async def generate_link_tokens(
    student_id: str,
    payload: TokenGenerationRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Generate distinct one-time QR tokens for multiple parents (e.g., Mère, Père)."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    student = await db.get(Student, student_id)
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.archived_at:
        raise HTTPException(status_code=400, detail="Archived students cannot receive new link tokens")

    tokens = []
    expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)
    for label in payload.labels:
        token = str(uuid.uuid4())
        new_link = PendingLink(
            school_id=student.school_id,
            student_id=student.id,
            token=token,
            label=label,
            expires_at=expires_at
        )
        db.add(new_link)
        tokens.append({"label": label, "token": token, "expires_at": expires_at})

    await record_audit_event(
        db,
        action="student.link_tokens_generated",
        actor=current_user,
        school_id=student.school_id,
        resource_type="student",
        resource_id=student.id,
        method=request.method,
        path=request.url.path,
        metadata={
            "labels": payload.labels,
            "token_count": len(tokens),
            "expires_in_hours": payload.expires_in_hours,
        },
    )
    await db.commit()
    return {"status": "success", "tokens": tokens}


@router.get("/students/{student_id}/links", response_model=list[ParentLinkAuditOut])
async def list_student_links(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all parent links (active, used, or revoked) for a student."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    # Join with User to get parent names
    stmt = select(PendingLink, User.full_name).outerjoin(
        User, PendingLink.parent_id == User.id
    ).where(
        PendingLink.student_id == student_id,
        PendingLink.school_id == current_user.school_id,
        (User.id.is_(None) | (User.school_id == current_user.school_id)),
    ).order_by(PendingLink.created_at.desc())

    result = await db.execute(stmt)
    out = []
    for row in result.all():
        link, parent_name = row
        out.append(ParentLinkAuditOut(
            id=link.id,
            label=link.label,
            device_platform=link.device_platform,
            device_fingerprint=link.device_fingerprint,
            ip_address=link.ip_address,
            used_at=link.used_at,
            revoked_at=link.revoked_at,
            parent_name=parent_name
        ))
    return out


@router.get("/students/{student_id}/parents", response_model=list[StudentParentOut])
async def get_student_parents(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all parents linked to a student."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    student = await db.get(Student, student_id)
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")

    stmt = (
        select(User.id, User.full_name, User.email)
        .join(StudentParent, StudentParent.parent_id == User.id)
        .where(
            StudentParent.student_id == student_id,
            StudentParent.school_id == current_user.school_id,
            User.school_id == current_user.school_id,
        )
        .order_by(User.full_name)
    )
    result = await db.execute(stmt)
    return [
        StudentParentOut(
            id=row.id,
            full_name=row.full_name,
            email=row.email,
        )
        for row in result.all()
    ]


@router.delete("/students/{student_id}/parents/{parent_id}")
async def unlink_parent_from_student(
    student_id: str,
    parent_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a parent/student relationship and force that parent to sign in again."""
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="User not assigned to a school")

    student = await db.get(Student, student_id)
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")

    link_res = await db.execute(
        select(StudentParent).where(
            StudentParent.school_id == current_user.school_id,
            StudentParent.student_id == student_id,
            StudentParent.parent_id == parent_id,
        )
    )
    if not link_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Parent link not found")

    await db.execute(
        delete(StudentParent).where(
            StudentParent.school_id == current_user.school_id,
            StudentParent.student_id == student_id,
            StudentParent.parent_id == parent_id,
        )
    )
    await db.execute(
        delete(RefreshToken).where(
            RefreshToken.school_id == current_user.school_id,
            RefreshToken.user_id == parent_id,
        )
    )
    parent_user = await db.get(User, parent_id)
    if parent_user and parent_user.school_id == current_user.school_id:
        parent_user.token_version = (parent_user.token_version or 0) + 1
    await record_audit_event(
        db,
        action="student.parent_unlinked",
        actor=current_user,
        school_id=current_user.school_id,
        resource_type="student",
        resource_id=student_id,
        method=request.method,
        path=request.url.path,
        metadata={"parent_id": parent_id, "sessions_revoked": True},
    )
    await db.commit()
    return {"status": "success", "sessions_revoked": True}


@router.post("/students/{student_id}/revoke-link/{link_id}")
async def revoke_student_link(
    student_id: str,
    link_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Revoke a parent's access.
    1. Mark link as revoked.
    2. Remove from StudentParent relationship.
    3. FORCE LOGOUT: Invalidate all active refresh tokens for that user.
    """
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    link = await db.get(PendingLink, link_id)
    if not link or link.student_id != student_id or link.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Link not found")

    if link.revoked_at:
        return {"message": "Droit déjà révoqué."}

    # 1. Mark Revoked
    link.revoked_at = datetime.now(timezone.utc)
    link.status = "revoked"
    parent_id = link.parent_id

    if parent_id:
        # 2. Remove Relationship
        stmt = delete(StudentParent).where(
            StudentParent.school_id == current_user.school_id,
            StudentParent.student_id == student_id,
            StudentParent.parent_id == parent_id
        )
        await db.execute(stmt)

        # 3. GLOBAL LOGOUT: Clear all sessions for this user
        # In a real environment, we'd delete based on family_id if we wanted to target one device,
        # but the user requested "Supprimer le lien device-level / invalidate tokens".
        # We delete all to be safe.
        await db.execute(
            delete(RefreshToken).where(
                RefreshToken.school_id == current_user.school_id,
                RefreshToken.user_id == parent_id,
            )
        )
        parent_user = await db.get(User, parent_id)
        if parent_user and parent_user.school_id == current_user.school_id:
            parent_user.token_version = (parent_user.token_version or 0) + 1

    await record_audit_event(
        db,
        action="student.link_revoked",
        actor=current_user,
        school_id=current_user.school_id,
        resource_type="student",
        resource_id=student_id,
        method=request.method,
        path=request.url.path,
        metadata={"link_id": link_id, "parent_id": parent_id},
    )
    await db.commit()
    return {"status": "success", "message": "Accès révoqué. Toutes les sessions du parent ont été invalidées."}
