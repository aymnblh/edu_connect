import io
import zipfile
from datetime import date, datetime, timezone
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models import Class, Semester, UserRole
from app.modules.academics.schemas import GradeCreate
from app.modules.reports.compute import AttendanceRow, CourseRow
from app.modules.reports.excel_export import build_grades_excel
from app.modules.reports.routers import report_cards as report_router
from app.modules.schools.excel_import import (
    build_student_import_template_xlsx,
    parse_flexible_date,
    read_xlsx_rows,
)
from tests.test_access_control_boundaries import FakeDb, FakeResult, compiled_sql, make_user


def _run_sync(coro):
    """Drive an async function backed by synchronous fakes without opening IOCP sockets."""
    try:
        while True:
            coro.send(None)
    except StopIteration as stop:
        return stop.value


def _sheet_texts(xlsx_bytes: bytes) -> tuple[list[str], dict[str, str]]:
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        sheet_names = [el.attrib["name"] for el in wb.iter() if el.tag.endswith("}sheet") or el.tag == "sheet"]
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = ["".join(si.itertext()) for si in ss if si.tag.endswith("}si") or si.tag == "si"]
        sheets_xml: dict[str, str] = {}
        for idx, name in enumerate(sheet_names, start=1):
            xml_text = zf.read(f"xl/worksheets/sheet{idx}.xml").decode("utf-8")
            for s_idx, val in enumerate(shared):
                xml_text = xml_text.replace(f"<v>{s_idx}</v>", f"<v>{val}</v>")
            sheets_xml[name] = xml_text
        return sheet_names, sheets_xml


def _sample_data():
    students = [
        {
            "id": "s1",
            "full_name": "Amine Benali",
            "student_number": "EDU26-001",
            "date_of_birth": date(2012, 5, 14),
            "place_of_birth": "Alger",
        },
        {
            "id": "s2",
            "full_name": "Yacine Haddad",
            "student_number": "EDU26-002",
            "date_of_birth": date(2012, 9, 2),
            "place_of_birth": "Oran",
        },
    ]
    courses = [
        CourseRow("c1", "اللغة العربية (Arabic)", 3.0),
        CourseRow("c2", "الرياضيات (Mathematics)", 4.0),
    ]
    grades = [
        SimpleNamespace(
            id="g1", student_id="s1", course_id="c1", subject="Arabic",
            score=15.0, max_score=20.0, grade_type="controle", comment="Tres bien",
            date=datetime(2026, 10, 10, tzinfo=timezone.utc),
        ),
        SimpleNamespace(
            id="g2", student_id="s1", course_id="c1", subject="Arabic",
            score=16.0, max_score=20.0, grade_type="devoir", comment=None,
            date=datetime(2026, 11, 2, tzinfo=timezone.utc),
        ),
        SimpleNamespace(
            id="g3", student_id="s1", course_id="c1", subject="Arabic",
            score=34.0, max_score=40.0, grade_type="examen", comment="Excellent",
            date=datetime(2026, 12, 1, tzinfo=timezone.utc),
        ),
        SimpleNamespace(
            id="g4", student_id="s2", course_id="c2", subject="Mathematics",
            score=18.0, max_score=20.0, grade_type="examen", comment=None,
            date=datetime(2026, 12, 2, tzinfo=timezone.utc),
        ),
    ]
    return students, courses, grades


def test_build_grades_excel_class_fr_and_ar_rtl():
    students, courses, grades = _sample_data()
    meta = {
        "school_name": "Ecole El Nour",
        "ministry_name": "Ministère de l'Éducation Nationale",
        "education_directorate": "Alger Centre",
        "school_subtitle": "Etablissement Prive",
        "school_city": "Alger",
        "director_title": "Le Directeur",
        "director_name": "M. Karim",
        "class_name": "1AM-A",
        "semester_name": "Trimester 1",
        "academic_year": "2026/2027",
    }

    fr_bytes = build_grades_excel(
        students=students,
        courses=courses,
        teachers_by_course={"c1": "Mme Salima", "c2": "M. Omar"},
        grades=grades,
        coefficients={"g1": 3.0, "g2": 3.0, "g3": 3.0, "g4": 4.0},
        attendance=[AttendanceRow("s1", "absent", False)],
        meta=meta,
        lang="fr",
    )
    fr_names, fr_sheets = _sheet_texts(fr_bytes)
    assert fr_names == ["Récapitulatif classe", "1-Amine Benali", "2-Yacine Haddad"]
    assert "Ecole El Nour" in fr_sheets["Récapitulatif classe"]
    assert "Alger Centre" in fr_sheets["1-Amine Benali"]
    assert "14/05/2012" in fr_sheets["1-Amine Benali"]
    assert "Mme Salima" in fr_sheets["1-Amine Benali"]
    assert "ROUND(F" in fr_sheets["1-Amine Benali"]

    ar_bytes = build_grades_excel(
        students=students,
        courses=courses,
        teachers_by_course={"c1": "أ. سليمة"},
        grades=grades,
        coefficients={"g1": 3.0, "g2": 3.0, "g3": 3.0, "g4": 4.0},
        attendance=[],
        meta={**meta, "ministry_name": ""},
        lang="ar",
    )
    ar_names, ar_sheets = _sheet_texts(ar_bytes)
    assert ar_names[0] == "كشف النقاط الإجمالي"
    assert 'rightToLeft="1"' in ar_sheets[ar_names[0]]
    assert "وزارة التربية الوطنية" in ar_sheets[ar_names[1]]
    assert "اللغة العربية" in ar_sheets[ar_names[1]]


def test_build_grades_excel_single_student_keeps_class_rank():
    students, courses, grades = _sample_data()
    xlsx_bytes = build_grades_excel(
        students=students,
        courses=courses,
        teachers_by_course={},
        grades=grades,
        coefficients={},
        attendance=[],
        meta={"school_name": "Ecole Test", "class_name": "1AM-A", "semester_name": "Trimester 1"},
        target_student_id="s1",
        lang="fr",
    )
    names, sheets = _sheet_texts(xlsx_bytes)
    assert names == ["Amine Benali"]
    assert "2 / 2" in sheets["Amine Benali"]


def test_xlsx_student_import_roundtrip_and_dates():
    from app.modules.schools.routers.admin_shared import _matricule_from_csv_row, is_valid_matricule
    from app.modules.schools.routers.setup import TEMPLATE_ROWS
    from app.modules.users.schemas import StudentCreate

    rows = [
        ("matricule", "prenom", "nom", "classe", "date_naissance", "lieu_naissance"),
        ("1001234567890123", "Amina", "Benali", "1AM-A", "2012-05-14", "Alger"),
        ("1001234567890124", "Yacine", "Haddad", "1AM-A", "03/11/2012", "Oran"),
    ]
    xlsx_bytes = build_student_import_template_xlsx(rows)
    parsed = read_xlsx_rows(xlsx_bytes)
    assert len(parsed) == 2
    assert parsed[0]["matricule"] == "1001234567890123"
    assert parsed[0]["prenom"] == "Amina"
    assert parsed[0]["lieu_naissance"] == "Alger"
    assert parse_flexible_date(parsed[0]["date_naissance"]) == date(2012, 5, 14)
    assert parse_flexible_date(parsed[1]["date_naissance"]) == date(2012, 11, 3)
    assert parse_flexible_date("41043") == date(2012, 5, 14)

    # Default template includes 16-digit matricule column
    assert "matricule" in TEMPLATE_ROWS[0]
    assert is_valid_matricule(TEMPLATE_ROWS[1][0])

    # Flexible 16-digit serial number / matricule header matching & Excel numeric cleanup
    assert _matricule_from_csv_row({"Numéro de série": "1001 2345 6789 0123"}) == "1001234567890123"
    assert _matricule_from_csv_row({"numero_serie": "1001234567890123.0"}) == "1001234567890123"
    assert _matricule_from_csv_row({"الرقم التسلسلي": "1001234567890123"}) == "1001234567890123"
    assert _matricule_from_csv_row({"serial_number": "1.00123456789012E+15"}) == "1001234567890120"
    assert is_valid_matricule("1001234567890123")
    assert not is_valid_matricule("123456")

    # StudentCreate validates optional 16-digit matricule
    ok_student = StudentCreate(full_name="Amina Benali", matricule="1001 2345 6789 0123")
    assert ok_student.matricule == "1001234567890123"
    with pytest.raises(ValidationError):
        StudentCreate(full_name="Amina Benali", matricule="12345")


def test_grade_create_validates_grade_type():
    g = GradeCreate(
        student_id="s1",
        student_name="Amine",
        subject="Maths",
        score=15,
        max_score=20,
        grade_type="examen",
    )
    assert g.grade_type == "examen"
    with pytest.raises(ValidationError):
        GradeCreate(
            student_id="s1",
            student_name="Amine",
            subject="Maths",
            score=15,
            max_score=20,
            grade_type="invalid_type",
        )


def test_export_report_cards_excel_auth_and_approved_filter():
    with pytest.raises(HTTPException) as exc:
        _run_sync(
            report_router.export_report_cards_excel(
                class_id="c1",
                semester_id="sem1",
                current_user=make_user("parent-1", UserRole.parent),
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    cls = Class(id="c1", school_id="school-a", name="1AM-A", join_code="ABC123")
    sem = Semester(
        id="sem1",
        school_id="school-a",
        name="Trimester 1",
        start_date=datetime(2026, 9, 15, tzinfo=timezone.utc),
        end_date=datetime(2026, 12, 15, tzinfo=timezone.utc),
    )
    db = FakeDb(
        get_map={(Class, "c1"): cls, (Semester, "sem1"): sem},
        results=[
            FakeResult([("s1", "Amine Benali", "EDU26-001", date(2012, 5, 14), "Alger")]),
            FakeResult([]),  # courses
            FakeResult([]),  # grades
            FakeResult([]),  # attendance
        ],
    )
    response = _run_sync(
        report_router.export_report_cards_excel(
            class_id="c1",
            semester_id="sem1",
            student_id=None,
            lang="fr",
            current_user=make_user("principal-a", UserRole.principal),
            db=db,
        )
    )
    assert response.status_code == 200
    assert response.media_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert response.body[:2] == b"PK"
    # Verify approved-only grades query was executed
    grades_sql = compiled_sql(db.executed[2])
    assert "grades.is_approved IS true" in grades_sql or "grades.is_approved = true" in grades_sql
