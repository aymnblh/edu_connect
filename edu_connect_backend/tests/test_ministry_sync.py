from datetime import date, datetime, timezone
import io
from types import SimpleNamespace

from fastapi import HTTPException, UploadFile
import pytest

from app.models import Class, ClassMember, ReportCard, School, Semester, Student, UserRole
from app.modules.academics.averages import module_average_from_grades
from app.modules.academics.schemas import GradeCreate
from app.modules.reports.compute import CourseRow, StudentRow, build_report_cards
from app.modules.reports.excel_export import build_grades_excel
from app.modules.reports.ministry_sync import (
    MinistryExportBlock,
    MinistryExportRow,
    build_ministry_grade_sheet_csv,
    build_ministry_grade_sheet_xlsx,
    parse_ministry_bulletins,
    parse_ministry_grade_sheet,
)
from app.modules.reports.routers import report_cards as report_router
from tests.test_access_control_boundaries import FakeDb, FakeResult, make_request, make_user, run


def _typed_grade(gid, gtype, score, *, student_id="s1", course_id="c1", subject="المعلوماتية"):
    return SimpleNamespace(
        id=gid,
        student_id=student_id,
        course_id=course_id,
        subject=subject,
        score=score,
        max_score=20.0,
        grade_type=gtype,
        comment=None,
        date=datetime(2026, 11, 15, tzinfo=timezone.utc),
    )


def test_algerian_module_average_formula_with_and_without_tp():
    # With TP: (01 + 02 + 03 + 2*09) / 5 = (14 + 16 + 15 + 2*17.5) / 5 = 80 / 5 = 16.0
    grades_with_tp = [
        _typed_grade("g1", "controle", 14.0),
        _typed_grade("g2", "tp", 16.0),
        _typed_grade("g3", "devoir", 15.0),
        _typed_grade("g4", "examen", 17.5),
    ]
    assert module_average_from_grades(grades_with_tp) == pytest.approx(16.0)

    # Without TP: (01 + 03 + 2*09) / 4 = (12 + 14 + 2*15) / 4 = 56 / 4 = 14.0
    grades_no_tp = [
        _typed_grade("g5", "controle", 12.0),
        _typed_grade("g6", "devoir", 14.0),
        _typed_grade("g7", "examen", 15.0),
    ]
    assert module_average_from_grades(grades_no_tp) == pytest.approx(14.0)

    # Report cards use the exact same weighted formula
    cards = build_report_cards(
        students=[StudentRow("s1", "أمزيان سراج الدين إياد", "EDU26-001")],
        courses=[CourseRow("c1", "المعلوماتية", 2.0)],
        grades=grades_with_tp,
        coefficients={},
        attendance=[],
        meta={"class_name": "1AS-L3", "semester_name": "Trimester 1"},
    )
    assert cards[0]["subjects"][0]["average"] == 16.0
    assert cards[0]["overall_average"] == 16.0


def test_grade_create_accepts_tp_and_guidance():
    g = GradeCreate(
        student_id="s1",
        student_name="Amine",
        subject="المعلوماتية",
        score=17.5,
        max_score=20,
        grade_type="tp",
        comment="عمل ممتاز",
        guidance="واصل بنفس الوتيرة",
    )
    assert g.grade_type == "tp"
    assert g.guidance == "واصل بنفس الوتيرة"


def test_ministry_csv_and_xlsx_roundtrip_multi_block():
    blocks = [
        MinistryExportBlock(
            directorate="مديرية التربية للجزائر شرق",
            school_name="ثانوية محمد بن رحال (رغاية)",
            semester_label="الفصل الأول",
            academic_year="2026-2027",
            class_name="أولى ثانوي جدع مشترك آداب 3",
            subject_name="المعلوماتية",
            class_code="3111003",
            term_code="20261",
            subject_code="09",
            school_code="16403003",
            include_tp=True,
            rows=[
                MinistryExportRow(
                    matricule="1001116380138700",
                    nom="أمزيان",
                    prenom="سراج الدين إياد",
                    date_n="2011-04-24",
                    c01=15.0,
                    c02=17.0,
                    c03=14.0,
                    c09=16.5,
                    obs="ممتاز",
                    cons="واصل",
                ),
            ],
        ),
        MinistryExportBlock(
            directorate="مديرية التربية للجزائر شرق",
            school_name="ثانوية محمد بن رحال (رغاية)",
            semester_label="الفصل الأول",
            academic_year="2026-2027",
            class_name="أولى ثانوي جدع مشترك علوم وتكنولوجيا 2",
            subject_name="المعلوماتية",
            class_code="3112002",
            term_code="20261",
            subject_code="09",
            school_code="16403003",
            include_tp=True,
            rows=[
                MinistryExportRow(
                    matricule="1101116410454700",
                    nom="آيت شعلال",
                    prenom="سيرين",
                    date_n="2011-08-31",
                    c01=18.0,
                    c02=19.0,
                    c03=17.0,
                    c09=18.5,
                    obs="جيد جدا",
                    cons="",
                ),
            ],
        ),
    ]

    csv_bytes = build_ministry_grade_sheet_csv(blocks)
    parsed_csv = parse_ministry_grade_sheet(csv_bytes, "notes.csv")
    assert len(parsed_csv) == 2
    assert parsed_csv[0].class_code == "3111003"
    assert parsed_csv[0].subject_code == "09"
    assert parsed_csv[0].school_code == "16403003"
    assert parsed_csv[0].has_tp is True
    assert parsed_csv[0].rows[0].matricule == "1001116380138700"
    assert parsed_csv[0].rows[0].c02 == 17.0
    assert parsed_csv[0].rows[0].c09 == 16.5
    assert parsed_csv[1].class_code == "3112002"
    assert parsed_csv[1].rows[0].date_of_birth == date(2011, 8, 31)

    xlsx_bytes = build_ministry_grade_sheet_xlsx(blocks)
    assert xlsx_bytes[:2] == b"PK"
    parsed_xlsx = parse_ministry_grade_sheet(xlsx_bytes, "notes.xlsx")
    assert len(parsed_xlsx) == 2
    assert parsed_xlsx[0].rows[0].matricule == "1001116380138700"
    assert parsed_xlsx[0].rows[0].c01 == 15.0
    assert parsed_xlsx[0].rows[0].c02 == 17.0
    assert parsed_xlsx[0].rows[0].obs == "ممتاز"


def test_parse_ministry_bulletins_from_excel_and_csv():
    # 1. Multi-sheet individual Excel transcript (generated by build_grades_excel)
    students = [
        {
            "id": "s1",
            "full_name": "أمزيان سراج الدين إياد",
            "student_number": "1001116380138700",
            "date_of_birth": date(2011, 4, 24),
            "place_of_birth": "الجزائر",
        }
    ]
    xlsx_bytes = build_grades_excel(
        students=students,
        courses=[CourseRow("c1", "المعلوماتية", 2.0)],
        teachers_by_course={"c1": "أ. كريم"},
        grades=[
            _typed_grade("g1", "controle", 14.0),
            _typed_grade("g2", "tp", 16.0),
            _typed_grade("g3", "devoir", 15.0),
            _typed_grade("g4", "examen", 17.5),
        ],
        coefficients={"g1": 2.0, "g2": 2.0, "g3": 2.0, "g4": 2.0},
        attendance=[],
        meta={"school_name": "ثانوية محمد بن رحال", "class_name": "1AS-L3", "semester_name": "Trimester 1"},
        lang="ar",
    )
    parsed_xlsx = parse_ministry_bulletins(xlsx_bytes, "bulletins.xlsx")
    assert len(parsed_xlsx) == 1
    assert parsed_xlsx[0].matricule == "1001116380138700"
    assert parsed_xlsx[0].overall_average == 16.0
    assert parsed_xlsx[0].subjects[0].average == 16.0

    # 2. Wide CSV summary keyed by matricule
    csv_text = (
        "رقم التعريف,اللقب والاسم,المعلوماتية,الرياضيات,المعدل العام,الرتبة,الغيابات,التقديرات\n"
        "1001116380138700,أمزيان سراج الدين إياد,16.00,15.00,15.50,1,2,نتائج جيدة\n"
    ).encode("utf-8-sig")
    parsed_csv = parse_ministry_bulletins(csv_text, "summary.csv")
    assert len(parsed_csv) == 1
    assert parsed_csv[0].matricule == "1001116380138700"
    assert parsed_csv[0].overall_average == 15.5
    assert parsed_csv[0].rank == 1
    assert parsed_csv[0].absences == 2
    assert len(parsed_csv[0].subjects) == 2


def test_import_ministry_bulletins_endpoint_matches_by_matricule(monkeypatch):
    async def noop_scan(*_args, **_kwargs):
        return None

    async def fake_notif(*_args, **_kwargs):
        return None

    monkeypatch.setattr(report_router, "scan_upload", noop_scan)
    monkeypatch.setattr(report_router, "create_notification", fake_notif)

    # Non-admin rejected
    upload = UploadFile(filename="bulletins.csv", file=io.BytesIO(b"matricule,moyenne generale\n1001116380138700,16\n"))
    with pytest.raises(HTTPException) as exc:
        run(
            report_router.import_ministry_bulletins(
                request=make_request("/report-cards/import-ministry-bulletins"),
                semester_id="sem-1",
                class_id=None,
                file=upload,
                current_user=make_user("teacher-1", UserRole.teacher),
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    sem = Semester(
        id="sem-1",
        school_id="school-a",
        name="Trimester 1",
        start_date=datetime(2026, 9, 15, tzinfo=timezone.utc),
        end_date=datetime(2026, 12, 15, tzinfo=timezone.utc),
    )
    school = School(id="school-a", name="ثانوية محمد بن رحال")
    student = Student(
        id="stu-1",
        school_id="school-a",
        full_name="أمزيان سراج الدين إياد",
        student_id="EDU26-001",
        matricule="1001116380138700",
    )
    cls = Class(id="cls-1", school_id="school-a", name="1AS-L3", join_code="ABC123")

    csv_bytes = (
        "matricule,nom et prenom,المعلوماتية,المعدل العام,الرتبة,التقديرات\n"
        "1001116380138700,أمزيان سراج الدين إياد,16.00,16.00,1,تهنئة\n"
        "9999999999999999,غير موجود,12.00,12.00,2,\n"
    ).encode("utf-8-sig")
    upload_ok = UploadFile(filename="bulletins.csv", file=io.BytesIO(csv_bytes))

    db = FakeDb(
        get_map={(Semester, "sem-1"): sem, (School, "school-a"): school},
        results=[
            FakeResult([student]),
            FakeResult([cls]),
            FakeResult([("stu-1", "cls-1")]),
            FakeResult([]),  # existing report cards
            FakeResult([("parent-1", "stu-1")]),
            FakeResult(),  # record_audit_event RLS context
        ],
    )
    res = run(
        report_router.import_ministry_bulletins(
            request=make_request("/report-cards/import-ministry-bulletins"),
            semester_id="sem-1",
            class_id=None,
            file=upload_ok,
            current_user=make_user("principal-a", UserRole.principal),
            db=db,
        )
    )
    assert res["imported"] == 1
    assert res["skipped"] == 1
    assert res["unmatched_matricules"] == ["9999999999999999"]
    assert res["parents_notified"] == 1
    saved_cards = [obj for obj in db.added if isinstance(obj, ReportCard)]
    assert len(saved_cards) == 1
    assert saved_cards[0].student_id == "stu-1"
    assert saved_cards[0].overall_average == 16.0
    assert saved_cards[0].data["source"] == "ministry"
    assert saved_cards[0].data["matricule"] == "1001116380138700"


def test_xlsx_parser_blocks_huge_column_ref_and_doctype_and_zip_bomb():
    import zipfile

    from app.modules.reports.ministry_sync import _read_xlsx_sheets_raw
    from app.modules.schools.excel_import import read_xlsx_rows

    # 1. Crafted huge column reference (ZZZZZZ1) must not OOM; valid A1/B1 still parsed.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                "<sheetData>"
                '<row r="1">'
                '<c r="A1" t="inlineStr"><is><t>full_name</t></is></c>'
                '<c r="ZZZZZZ1" t="inlineStr"><is><t>boom</t></is></c>'
                "</row>"
                '<row r="2">'
                '<c r="A2" t="inlineStr"><is><t>Amine</t></is></c>'
                "</row>"
                "</sheetData></worksheet>"
            ),
        )
    rows = read_xlsx_rows(buf.getvalue())
    assert rows == [{"full_name": "Amine"}]
    raw_sheets = _read_xlsx_sheets_raw(buf.getvalue())
    assert raw_sheets[0][1][0] == ["full_name"]

    # 2. DTD / ENTITY declaration must be rejected.
    buf_dtd = io.BytesIO()
    with zipfile.ZipFile(buf_dtd, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "bar">]><worksheet/>',
        )
    with pytest.raises(ValueError):
        _read_xlsx_sheets_raw(buf_dtd.getvalue())
    with pytest.raises(ValueError):
        read_xlsx_rows(buf_dtd.getvalue())


def test_formula_injection_neutralized_in_ministry_csv_xlsx_and_grade_excel():
    import zipfile

    payload_block = MinistryExportBlock(
        directorate="=HYPERLINK(\"http://evil.example\")",
        school_name="+cmd|' /C calc'!A0",
        semester_label="الفصل الأول",
        academic_year="2026-2027",
        class_name="1AS",
        subject_name="Math",
        class_code="3111003",
        term_code="20261",
        subject_code="09",
        school_code="16403003",
        include_tp=False,
        rows=[
            MinistryExportRow(
                matricule="1001116380138700",
                nom="=1+1",
                prenom="@SUM(A1:A2)",
                date_n="2011-04-24",
                c01=15.0,
                c03=14.0,
                c09=16.0,
                obs="-2+3",
                cons="+IMPORTXML()",
            )
        ],
    )
    csv_text = build_ministry_grade_sheet_csv([payload_block]).decode("utf-8-sig")
    assert "'=1+1" in csv_text
    assert "'@SUM(A1:A2)" in csv_text
    assert "'-2+3" in csv_text
    assert "'+IMPORTXML()" in csv_text

    xlsx_bytes = build_ministry_grade_sheet_xlsx([payload_block])
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "<f>" not in sheet_xml

    # build_grades_excel must not emit <f> for malicious student name / observation
    grades_xlsx = build_grades_excel(
        students=[{"id": "s1", "full_name": "=CMD|'/C calc'!A0", "student_number": "1001"}],
        courses=[CourseRow("c1", "Math", 2.0)],
        teachers_by_course={"c1": "=EVIL()"},
        grades=[_typed_grade("g1", "controle", 15.0)],
        coefficients={"g1": 2.0},
        attendance=[],
        meta={"school_name": "+School", "class_name": "1AS", "semester_name": "T1"},
        lang="fr",
    )
    with zipfile.ZipFile(io.BytesIO(grades_xlsx)) as zf:
        shared_xml = zf.read("xl/sharedStrings.xml").decode("utf-8")
        assert "'=CMD|'/C calc'!A0" in shared_xml


def test_ministry_parser_rejects_nan_and_infinity():
    csv_bytes = (
        "رقم التعريف,اللقب والاسم,المعلوماتية,المعدل العام\n"
        "1001116380138700,Amine,NaN,inf\n"
    ).encode("utf-8-sig")
    parsed = parse_ministry_bulletins(csv_bytes, "nan.csv")
    assert parsed == []
