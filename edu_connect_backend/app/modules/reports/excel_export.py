"""Official Excel (.xlsx) grade transcript generator (class summary + individual sheets)."""
from __future__ import annotations

import base64
import io
import re
from collections import defaultdict
from datetime import date, datetime
from typing import Iterable, Literal

import xlsxwriter

from app.core.export_safety import csv_safe_cell
from app.modules.academics.averages import grade_score_on_twenty, module_average_from_grades
from app.modules.reports.compute import AttendanceRow, CourseRow, competition_ranks, mention_for

Lang = Literal["fr", "ar", "en"]

_SHEET_INVALID_CHARS = re.compile(r"[\[\]\*\?:/\\]")

_ARABIC_SUBJECTS = {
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
    "physics": "العلوم الفيزيائية والتكنولوجيا",
    "chemistry": "العلوم الفيزيائية والتكنولوجيا",
    "physics/chemistry": "العلوم الفيزيائية والتكنولوجيا",
    "physique": "العلوم الفيزيائية والتكنولوجيا",
    "physique chimie": "العلوم الفيزيائية والتكنولوجيا",
    "physique/chimie": "العلوم الفيزيائية والتكنولوجيا",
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
    "pe": "التربية البدنية والرياضية",
    "sports": "التربية البدنية والرياضية",
    "sport": "التربية البدنية والرياضية",
    "education physique": "التربية البدنية والرياضية",
    "informatique": "المعلوماتية",
    "informatics": "المعلوماتية",
    "computer science": "المعلوماتية",
    "arts": "التربية التشكيلية",
    "art": "التربية التشكيلية",
    "education artistique": "التربية التشكيلية",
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

_LABELS: dict[str, dict[str, str]] = {
    "ar": {
        "republic": "الجمهورية الجزائرية الديمقراطية الشعبية",
        "ministry_default": "وزارة التربية الوطنية",
        "directorate_prefix": "مديرية التربية لولاية",
        "school_prefix": "المؤسسة",
        "sheet_title": "كشف تقويم نتائج",
        "summary_tab": "كشف النقاط الإجمالي",
        "summary_title": "الكشف الإجمالي لنتائج القسم",
        "academic_year": "السنة الدراسية",
        "class_label": "القسم",
        "student_name": "اللقب والاسم",
        "birth_info": "تاريخ ومكان الازدياد",
        "birth_date_col": "تاريخ الازدياد",
        "student_number": "رقم التلميذ",
        "col_index": "الرقم",
        "col_subject": "المواد (والأساتذة)",
        "col_cc": "المراقبة المستمرة / 20",
        "col_tp": "الأعمال التطبيقية / 20",
        "col_devoir": "الفرض / 20",
        "col_total_cc": "المجموع / 40",
        "col_exam": "الاختبار / 20",
        "col_avg": "المعدل الفصلي / 20",
        "col_coef": "معامل المادة",
        "col_weighted": "المجموع بالمعامل",
        "col_obs": "الملاحظات التربوية",
        "coef_row": "المعامل",
        "overall_col": "المعدل العام / 20",
        "rank_col": "الرتبة",
        "absences_col": "الغيابات",
        "mention_col": "التقدير / الملاحظة",
        "absences_detail": "عدد الغيابات: {absences} (مبررة: {justified} | تأخرات: {lates})",
        "general_total": "المجموع العام",
        "term_average": "المعدل الفصلي / 20",
        "class_average": "معدل القسم / 20",
        "rank_value": "{rank} من {size}",
        "general_notes": "ملاحظات عامة",
        "council_decision": "قرار مجلس القسم",
        "awards_sanctions": "إجازات أو عقوبات",
        "issued_at": "حرر بـ {city} في {date}",
        "director_sign": "{title} (اللقب، الاسم، الختم والإمضاء)",
        "class_mean_row": "معدل القسم",
        "class_max_row": "أعلى معدل",
        "class_min_row": "أدنى معدل",
        "mention_felicitations": "تهنئة",
        "mention_encouragements": "تشجيع",
        "mention_tableau_honneur": "لوحة الشرف",
        "single_copy_note": "لا تسلم إلا نسخة واحدة من هذا الكشف",
    },
    "fr": {
        "republic": "République Algérienne Démocratique et Populaire",
        "ministry_default": "Ministère de l'Éducation Nationale",
        "directorate_prefix": "Direction de l'Éducation de la Wilaya",
        "school_prefix": "Établissement",
        "sheet_title": "Relevé d'évaluation des résultats",
        "summary_tab": "Récapitulatif classe",
        "summary_title": "Procès-verbal récapitulatif des notes",
        "academic_year": "Année scolaire",
        "class_label": "Classe",
        "student_name": "Nom et Prénom",
        "birth_info": "Date et lieu de naissance",
        "birth_date_col": "Date de naissance",
        "student_number": "Matricule",
        "col_index": "N°",
        "col_subject": "Matières (et Enseignants)",
        "col_cc": "Contrôle continu /20",
        "col_tp": "TP / Oral /20",
        "col_devoir": "Devoir /20",
        "col_total_cc": "Total contrôles /40",
        "col_exam": "Examen /20",
        "col_avg": "Moyenne /20",
        "col_coef": "Coefficient",
        "col_weighted": "Moy. × Coeff.",
        "col_obs": "Observations pédagogiques",
        "coef_row": "Coefficient",
        "overall_col": "Moyenne Générale /20",
        "rank_col": "Rang",
        "absences_col": "Absences",
        "mention_col": "Mention / Appréciation",
        "absences_detail": "Absences : {absences} (justifiées : {justified} | retards : {lates})",
        "general_total": "Total général",
        "term_average": "Moyenne générale /20",
        "class_average": "Moyenne de classe /20",
        "rank_value": "{rank} / {size}",
        "general_notes": "Appréciation générale",
        "council_decision": "Décision du conseil de classe",
        "awards_sanctions": "Distinctions ou sanctions",
        "issued_at": "Fait à {city}, le {date}",
        "director_sign": "{title} (Nom, cachet et signature)",
        "class_mean_row": "Moyenne de la classe",
        "class_max_row": "Note maximale",
        "class_min_row": "Note minimale",
        "mention_felicitations": "Félicitations",
        "mention_encouragements": "Encouragements",
        "mention_tableau_honneur": "Tableau d'honneur",
        "single_copy_note": "Il n'est délivré qu'un seul exemplaire de ce relevé.",
    },
    "en": {
        "republic": "People's Democratic Republic of Algeria",
        "ministry_default": "Ministry of National Education",
        "directorate_prefix": "Directorate of Education",
        "school_prefix": "School",
        "sheet_title": "Academic Grade Transcript",
        "summary_tab": "Class Summary",
        "summary_title": "Class Grade Summary Sheet",
        "academic_year": "Academic Year",
        "class_label": "Class",
        "student_name": "Full Name",
        "birth_info": "Date & Place of Birth",
        "birth_date_col": "Date of Birth",
        "student_number": "Student ID",
        "col_index": "#",
        "col_subject": "Subjects (and Teachers)",
        "col_cc": "Continuous /20",
        "col_tp": "Lab / Oral /20",
        "col_devoir": "Assignment /20",
        "col_total_cc": "Subtotal /40",
        "col_exam": "Exam /20",
        "col_avg": "Subject Avg /20",
        "col_coef": "Coeff.",
        "col_weighted": "Weighted",
        "col_obs": "Teacher Remarks",
        "coef_row": "Coefficient",
        "overall_col": "General Average /20",
        "rank_col": "Rank",
        "absences_col": "Absences",
        "mention_col": "Distinction",
        "absences_detail": "Absences: {absences} (justified: {justified} | lates: {lates})",
        "general_total": "Weighted Total",
        "term_average": "General Average /20",
        "class_average": "Class Average /20",
        "rank_value": "{rank} / {size}",
        "general_notes": "General Remarks",
        "council_decision": "Class Council Decision",
        "awards_sanctions": "Awards or Sanctions",
        "issued_at": "Issued in {city}, on {date}",
        "director_sign": "{title} (Name, stamp and signature)",
        "class_mean_row": "Class Average",
        "class_max_row": "Highest",
        "class_min_row": "Lowest",
        "mention_felicitations": "Congratulations",
        "mention_encouragements": "Encouragement",
        "mention_tableau_honneur": "Honor Roll",
        "single_copy_note": "Only one original copy of this transcript is issued.",
    },
}


def _norm(value: str | None) -> str:
    return " ".join((value or "").strip().casefold().split())


def _contains_arabic(value: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in value)


def _localize_subject(raw_subject: str, lang: Lang) -> str:
    text = (raw_subject or "").strip()
    if not text:
        return "-"
    if lang == "ar":
        if _contains_arabic(text):
            return text.split("(", 1)[0].strip()
        return _ARABIC_SUBJECTS.get(_norm(text), text)
    if "(" in text and ")" in text and _contains_arabic(text):
        # e.g. "اللغة العربية (Arabic)" -> extract parenthesized Latin label
        inner = text.split("(", 1)[1].rsplit(")", 1)[0].strip()
        if inner:
            return inner
    return text


def _localize_semester(name: str | None, lang: Lang) -> str:
    raw = (name or "").strip()
    norm = _norm(raw)
    if lang == "ar":
        mapping = {
            "trimester 1": "الفصل الأول",
            "trimestre 1": "الفصل الأول",
            "الثلاثي 1": "الفصل الأول",
            "trimester 2": "الفصل الثاني",
            "trimestre 2": "الفصل الثاني",
            "الثلاثي 2": "الفصل الثاني",
            "trimester 3": "الفصل الثالث",
            "trimestre 3": "الفصل الثالث",
            "الثلاثي 3": "الفصل الثالث",
        }
        return mapping.get(norm, raw or "الفصل")
    return raw or ("Trimestre" if lang == "fr" else "Term")


def _appreciation_for_avg(avg: float | None, mention_key: str | None, lang: Lang) -> str:
    if avg is None:
        return ""
    labels = _LABELS[lang]
    if mention_key:
        translated = labels.get(f"mention_{mention_key}")
        if translated:
            return translated
    if lang == "ar":
        if avg >= 16:
            return "نتائج ممتازة"
        if avg >= 14:
            return "نتائج جيدة"
        if avg >= 12:
            return "فوق المتوسط"
        if avg >= 10:
            return "نتائج متوسطة"
        return "تحتاج إلى مجهود"
    if lang == "en":
        if avg >= 16:
            return "Excellent"
        if avg >= 14:
            return "Very Good"
        if avg >= 12:
            return "Above Average"
        if avg >= 10:
            return "Pass"
        return "Needs Improvement"
    if avg >= 16:
        return "Excellent travail"
    if avg >= 14:
        return "Très bien"
    if avg >= 12:
        return "Assez bien"
    if avg >= 10:
        return "Passable"
    return "Doit fournir plus d'efforts"


def _safe_sheet_name(name: str, used: set[str]) -> str:
    cleaned = _SHEET_INVALID_CHARS.sub("-", (name or "Eleve").strip()) or "Eleve"
    cleaned = cleaned[:31].strip()
    candidate = cleaned
    counter = 2
    while candidate.casefold() in used:
        suffix = f" ({counter})"
        candidate = f"{cleaned[:31 - len(suffix)]}{suffix}"
        counter += 1
    used.add(candidate.casefold())
    return candidate


def _decode_logo_bytes(logo_data: str | None) -> tuple[bytes, str] | None:
    if not logo_data or not logo_data.startswith("data:image/"):
        return None
    header, _, b64 = logo_data.partition(",")
    if not b64 or ";base64" not in header:
        return None
    mime = header[5:].split(";", 1)[0].lower()
    if mime not in {"image/png", "image/jpeg", "image/jpg"}:
        return None
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return None
    ext = "png" if mime == "image/png" else "jpg"
    return raw, ext


def _format_birth_info(dob: date | None, pob: str | None, lang: Lang) -> str:
    dob_str = dob.strftime("%d/%m/%Y") if dob else ""
    pob_str = (pob or "").strip()
    if dob_str and pob_str:
        sep = " بـ " if lang == "ar" else (" à " if lang == "fr" else " in ")
        return f"{dob_str}{sep}{pob_str}"
    return dob_str or pob_str or "—"


def _classify_module_grades(module_grades: list) -> tuple[float | None, float | None, float | None, float | None, str]:
    """Return (controle_avg, tp_avg, devoir_avg, exam_avg, joined_comments) all normalized on /20."""
    ordered = sorted(module_grades, key=lambda g: getattr(g, "date", datetime.min))
    controls: list[float] = []
    tps: list[float] = []
    devoirs: list[float] = []
    exams: list[float] = []
    untyped_regular: list[float] = []
    comments: list[str] = []

    for g in ordered:
        score_20 = grade_score_on_twenty(g)
        comment = (getattr(g, "comment", None) or "").strip()
        if comment:
            comments.append(comment)
        gtype = getattr(g, "grade_type", None)
        if gtype == "controle":
            controls.append(score_20)
        elif gtype == "tp":
            tps.append(score_20)
        elif gtype == "devoir":
            devoirs.append(score_20)
        elif gtype == "examen":
            exams.append(score_20)
        else:
            max_score = getattr(g, "max_score", 20.0) or 20.0
            if max_score > 20:
                exams.append(score_20)
            else:
                untyped_regular.append(score_20)

    for score_20 in untyped_regular:
        if not controls:
            controls.append(score_20)
        elif not devoirs:
            devoirs.append(score_20)
        else:
            controls.append(score_20)

    cc_val = round(sum(controls) / len(controls), 2) if controls else None
    tp_val = round(sum(tps) / len(tps), 2) if tps else None
    dev_val = round(sum(devoirs) / len(devoirs), 2) if devoirs else None
    ex_val = round(sum(exams) / len(exams), 2) if exams else None
    obs = " | ".join(dict.fromkeys(comments))
    return cc_val, tp_val, dev_val, ex_val, obs


def build_grades_excel(
    *,
    students: Iterable[dict],
    courses: Iterable[CourseRow],
    teachers_by_course: dict[str, str],
    grades: Iterable,
    coefficients: dict[str, float],
    attendance: Iterable[AttendanceRow],
    meta: dict[str, str | None],
    mention_thresholds: dict | None = None,
    target_student_id: str | None = None,
    lang: Lang = "fr",
    logo_data: str | None = None,
) -> bytes:
    """Build an .xlsx workbook with a class summary sheet and/or individual official transcripts."""
    lbl = _LABELS[lang]
    is_rtl = lang == "ar"

    student_list = list(students)
    modules: dict[str, dict] = {}
    by_name: dict[str, str] = {}
    for course in courses:
        key = f"course:{course.course_id}"
        modules[key] = {
            "subject": course.name,
            "teacher": teachers_by_course.get(course.course_id, ""),
            "coefficient": float(course.coefficient) if course.coefficient and course.coefficient > 0 else 1.0,
        }
        by_name[_norm(course.name)] = key

    grouped_grades: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for g in grades:
        key = f"course:{g.course_id}" if g.course_id else None
        if key not in modules:
            normalized = _norm(g.subject)
            key = by_name.get(normalized, f"subject:{normalized}")
            modules.setdefault(
                key,
                {
                    "subject": g.subject or "-",
                    "teacher": "",
                    "coefficient": float(coefficients.get(g.id, 1.0) or 1.0),
                },
            )
        grouped_grades[g.student_id][key].append(g)

    module_keys = sorted(modules, key=lambda k: _norm(_localize_subject(modules[k]["subject"], lang)))

    # Compute exact averages across the whole class so rank & class average are accurate even for 1-student export.
    subject_avgs: dict[str, dict[str, float | None]] = {}
    overall_avgs: dict[str, float | None] = {}
    for st in student_list:
        sid = st["id"]
        st_sub: dict[str, float | None] = {}
        w_sum = 0.0
        c_sum = 0.0
        for key in module_keys:
            mgrades = grouped_grades[sid].get(key, [])
            avg = module_average_from_grades(mgrades)
            if avg is not None:
                st_sub[key] = round(avg, 2)
                coef = modules[key]["coefficient"]
                w_sum += st_sub[key] * coef
                c_sum += coef
            else:
                st_sub[key] = None
        subject_avgs[sid] = st_sub
        overall_avgs[sid] = round(w_sum / c_sum, 2) if c_sum > 0 else None

    ranks = competition_ranks(overall_avgs)
    ranked_count = sum(1 for v in overall_avgs.values() if v is not None)
    valid_overall = [v for v in overall_avgs.values() if v is not None]
    class_overall_avg = round(sum(valid_overall) / len(valid_overall), 2) if valid_overall else None

    absences: dict[str, dict[str, int]] = defaultdict(
        lambda: {"absences": 0, "justified_absences": 0, "lates": 0}
    )
    for row in attendance:
        counts = absences[row.student_id]
        if row.status == "absent":
            counts["absences"] += 1
            if row.is_justified:
                counts["justified_absences"] += 1
        elif row.status == "late":
            counts["lates"] += 1

    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False})

    # Shared Formats
    font_name = "Arial"
    f_republic = workbook.add_format(
        {"font_name": font_name, "font_size": 12, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "bg_color": "#EEF3F8"}
    )
    f_header_box = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "text_wrap": True}
    )
    f_header_title = workbook.add_format(
        {"font_name": font_name, "font_size": 12, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "bg_color": "#0F3D5E", "font_color": "#FFFFFF"}
    )
    f_meta_box = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "bold": True, "align": "right" if is_rtl else "left", "valign": "vcenter", "border": 1, "bg_color": "#F8FAFC", "text_wrap": True}
    )
    f_th = workbook.add_format(
        {"font_name": font_name, "font_size": 9, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "bg_color": "#1E3A5F", "font_color": "#FFFFFF", "text_wrap": True}
    )
    f_th_sub = workbook.add_format(
        {"font_name": font_name, "font_size": 9, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "bg_color": "#DCE6F1", "font_color": "#0F172A"}
    )
    f_subject = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "bold": True, "align": "right" if is_rtl else "left", "valign": "vcenter", "border": 1, "text_wrap": True}
    )
    f_num = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "align": "center", "valign": "vcenter", "border": 1, "num_format": "0.00"}
    )
    f_num_bold = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "num_format": "0.00", "bg_color": "#F1F5F9"}
    )
    f_coef = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "num_format": "0.##"}
    )
    f_int = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "align": "center", "valign": "vcenter", "border": 1, "num_format": "0"}
    )
    f_text = workbook.add_format(
        {"font_name": font_name, "font_size": 9, "align": "right" if is_rtl else "left", "valign": "vcenter", "border": 1, "text_wrap": True}
    )
    f_text_center = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "align": "center", "valign": "vcenter", "border": 1, "text_wrap": True}
    )
    f_total_label = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "bg_color": "#E2E8F0"}
    )
    f_total_num = workbook.add_format(
        {"font_name": font_name, "font_size": 11, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "bg_color": "#E2E8F0", "num_format": "0.00"}
    )
    f_footer = workbook.add_format(
        {"font_name": font_name, "font_size": 10, "bold": True, "align": "right" if is_rtl else "left", "valign": "vcenter"}
    )
    f_note = workbook.add_format(
        {"font_name": font_name, "font_size": 8, "italic": True, "align": "center", "valign": "vcenter", "font_color": "#475569"}
    )

    ministry = (meta.get("ministry_name") or "").strip() or lbl["ministry_default"]
    directorate = (meta.get("education_directorate") or "").strip()
    directorate_line = (
        f"{lbl['directorate_prefix']} : {directorate}" if directorate else f"{lbl['directorate_prefix']} : .........."
    )
    school_name = (meta.get("school_name") or "").strip()
    school_subtitle = (meta.get("school_subtitle") or "").strip()
    school_line = f"{lbl['school_prefix']} : {school_name}"
    if school_subtitle:
        school_line = f"{school_line}\n{school_subtitle}"
    semester_label = _localize_semester(meta.get("semester_name"), lang)
    academic_year = (meta.get("academic_year") or "").strip() or "—"
    class_name = (meta.get("class_name") or "").strip() or "—"
    city = (meta.get("school_city") or "").strip() or "Alger"
    director_title = (meta.get("director_title") or "").strip() or ("مدير المؤسسة" if is_rtl else "Le Directeur")
    director_name = (meta.get("director_name") or "").strip()
    today_str = datetime.now().strftime("%d/%m/%Y")
    logo_decoded = _decode_logo_bytes(logo_data)

    used_sheet_names: set[str] = set()

    # ── 1. Class Summary Sheet (when exporting full class) ───────────────────
    if target_student_id is None:
        summary = workbook.add_worksheet(_safe_sheet_name(lbl["summary_tab"], used_sheet_names))
        if is_rtl:
            summary.right_to_left()
        summary.set_landscape()
        summary.set_paper(9)  # A4
        summary.fit_to_pages(1, 0)
        summary.hide_gridlines(2)

        total_cols = 4 + len(module_keys) + 4  # #, Name, Matricule, DOB | subjects... | Overall, Rank, Absences, Mention
        last_col = max(total_cols - 1, 7)

        summary.set_row(0, 24)
        summary.set_row(1, 26)
        summary.set_row(2, 24)
        summary.merge_range(0, 0, 0, last_col, lbl["republic"], f_republic)

        mid_start = max(2, last_col // 3)
        mid_end = max(mid_start + 1, (2 * last_col) // 3)
        summary.merge_range(1, 0, 1, mid_start - 1, csv_safe_cell(ministry), f_header_box)
        summary.merge_range(1, mid_start, 1, mid_end, csv_safe_cell(f"{lbl['summary_title']} — {semester_label}"), f_header_title)
        summary.merge_range(1, mid_end + 1, 1, last_col, csv_safe_cell(directorate_line), f_header_box)

        summary.merge_range(2, 0, 2, mid_start - 1, csv_safe_cell(school_line), f_meta_box)
        summary.merge_range(2, mid_start, 2, mid_end, csv_safe_cell(f"{lbl['class_label']} : {class_name}"), f_meta_box)
        summary.merge_range(2, mid_end + 1, 2, last_col, csv_safe_cell(f"{lbl['academic_year']} : {academic_year}"), f_meta_box)

        # Table headers (rows 4 and 5)
        h_row = 4
        c_row = 5
        summary.set_row(h_row, 32)
        summary.set_row(c_row, 20)

        fixed_left = [lbl["col_index"], lbl["student_name"], lbl["student_number"], lbl["birth_date_col"]]
        for idx, title in enumerate(fixed_left):
            summary.write(h_row, idx, title, f_th)
            summary.write(c_row, idx, lbl["coef_row"] if idx == 1 else "—", f_th_sub)

        for offset, key in enumerate(module_keys):
            col = 4 + offset
            summary.write_string(h_row, col, csv_safe_cell(_localize_subject(modules[key]["subject"], lang)), f_th)
            summary.write_number(c_row, col, modules[key]["coefficient"], f_th_sub)
            summary.set_column(col, col, 12)

        tail_start = 4 + len(module_keys)
        tail_headers = [lbl["overall_col"], lbl["rank_col"], lbl["absences_col"], lbl["mention_col"]]
        for t_idx, title in enumerate(tail_headers):
            summary.write(h_row, tail_start + t_idx, title, f_th)
            summary.write(c_row, tail_start + t_idx, "20" if t_idx == 0 else "—", f_th_sub)

        summary.set_column(0, 0, 5)
        summary.set_column(1, 1, 26)
        summary.set_column(2, 2, 14)
        summary.set_column(3, 3, 14)
        summary.set_column(tail_start, tail_start, 15)
        summary.set_column(tail_start + 1, tail_start + 1, 8)
        summary.set_column(tail_start + 2, tail_start + 2, 10)
        summary.set_column(tail_start + 3, tail_start + 3, 20)

        first_data_row = 6
        for idx, st in enumerate(student_list):
            r = first_data_row + idx
            sid = st["id"]
            summary.set_row(r, 20)
            summary.write_number(r, 0, idx + 1, f_int)
            summary.write_string(r, 1, csv_safe_cell(st["full_name"]), f_subject)
            summary.write_string(r, 2, csv_safe_cell(st.get("student_number") or "—"), f_text_center)
            summary.write_string(r, 3, st["date_of_birth"].strftime("%d/%m/%Y") if st.get("date_of_birth") else "—", f_text_center)

            for offset, key in enumerate(module_keys):
                col = 4 + offset
                val = subject_avgs[sid][key]
                if val is not None:
                    summary.write_number(r, col, val, f_num)
                else:
                    summary.write(r, col, "", f_num)

            ov = overall_avgs[sid]
            if module_keys:
                first_sub_col = xlsxwriter.utility.xl_col_to_name(4)
                last_sub_col = xlsxwriter.utility.xl_col_to_name(4 + len(module_keys) - 1)
                coef_range = f"${first_sub_col}${c_row + 1}:${last_sub_col}${c_row + 1}"
                val_range = f"{first_sub_col}{r + 1}:{last_sub_col}{r + 1}"
                # Weighted average formula across graded subjects
                formula = (
                    f'=IF(SUMIFS({coef_range},{val_range},">=0")>0,'
                    f'ROUND(SUMPRODUCT({val_range},{coef_range})/SUMIFS({coef_range},{val_range},">=0"),2),"")'
                )
                summary.write_formula(r, tail_start, formula, f_num_bold, value=ov if ov is not None else "")
            elif ov is not None:
                summary.write_number(r, tail_start, ov, f_num_bold)
            else:
                summary.write(r, tail_start, "", f_num_bold)

            rk = ranks.get(sid)
            if rk is not None:
                summary.write_number(r, tail_start + 1, rk, f_int)
            else:
                summary.write(r, tail_start + 1, "—", f_text_center)

            summary.write_number(r, tail_start + 2, absences[sid]["absences"], f_int)
            mention_key = mention_for(ov, mention_thresholds)
            summary.write(r, tail_start + 3, _appreciation_for_avg(ov, mention_key, lang), f_text_center)

        last_data_row = first_data_row + max(len(student_list) - 1, 0)
        stats_rows = [
            (lbl["class_mean_row"], "AVERAGE"),
            (lbl["class_max_row"], "MAX"),
            (lbl["class_min_row"], "MIN"),
        ]
        for s_offset, (s_label, fn_name) in enumerate(stats_rows):
            sr = last_data_row + 1 + s_offset
            summary.set_row(sr, 20)
            summary.merge_range(sr, 0, sr, 3, s_label, f_total_label)
            if student_list:
                for col in range(4, tail_start + 1):
                    col_letter = xlsxwriter.utility.xl_col_to_name(col)
                    rng = f"{col_letter}{first_data_row + 1}:{col_letter}{last_data_row + 1}"
                    summary.write_formula(sr, col, f'=IFERROR(ROUND({fn_name}({rng}),2),"")', f_total_num)
            for col in range(tail_start + 1, tail_start + 4):
                summary.write(sr, col, "", f_total_label)

    # ── 2. Individual Student Transcript Sheets ──────────────────────────────
    has_any_tp = any(getattr(g, "grade_type", None) == "tp" for g in grades)

    students_to_render = (
        [st for st in student_list if st["id"] == target_student_id]
        if target_student_id is not None
        else student_list
    )

    for idx, st in enumerate(students_to_render, start=1):
        sid = st["id"]
        tab_base = st["full_name"] if target_student_id is not None else f"{idx}-{st['full_name']}"
        ws = workbook.add_worksheet(_safe_sheet_name(tab_base, used_sheet_names))
        if is_rtl:
            ws.right_to_left()
        ws.set_portrait()
        ws.set_paper(9)
        ws.fit_to_pages(1, 1)
        ws.hide_gridlines(2)

        # Column widths: A..I (9 cols) without TP, A..J (10 cols) with TP
        col_widths = (
            [26, 12, 12, 12, 13, 12, 13, 10, 14, 28]
            if has_any_tp
            else [26, 13, 12, 13, 12, 13, 10, 14, 28]
        )
        last_col = len(col_widths) - 1
        for c_idx, width in enumerate(col_widths):
            ws.set_column(c_idx, c_idx, width)

        # Header block (rows 0..3)
        ws.set_row(0, 24)
        ws.set_row(1, 30)
        ws.set_row(2, 28)
        ws.set_row(3, 26)
        ws.merge_range(0, 0, 0, last_col, lbl["republic"], f_republic)
        ws.merge_range(1, 0, 1, 2, csv_safe_cell(ministry), f_header_box)
        ws.merge_range(1, 3, 1, 5 + (1 if has_any_tp else 0), csv_safe_cell(f"{lbl['sheet_title']} : {semester_label}"), f_header_title)
        ws.merge_range(1, 6 + (1 if has_any_tp else 0), 1, last_col, csv_safe_cell(directorate_line), f_header_box)

        ws.merge_range(2, 0, 2, 2, csv_safe_cell(school_line), f_meta_box)
        ws.merge_range(2, 3, 2, 5 + (1 if has_any_tp else 0), csv_safe_cell(f"{lbl['academic_year']} : {academic_year}"), f_meta_box)
        ws.merge_range(2, 6 + (1 if has_any_tp else 0), 2, last_col, csv_safe_cell(f"{lbl['student_number']} : {st.get('student_number') or '—'}"), f_meta_box)

        birth_str = _format_birth_info(st.get("date_of_birth"), st.get("place_of_birth"), lang)
        ws.merge_range(3, 0, 3, 2, csv_safe_cell(f"{lbl['student_name']} : {st['full_name']}"), f_meta_box)
        ws.merge_range(3, 3, 3, 5 + (1 if has_any_tp else 0), csv_safe_cell(f"{lbl['birth_info']} : {birth_str}"), f_meta_box)
        ws.merge_range(3, 6 + (1 if has_any_tp else 0), 3, last_col, csv_safe_cell(f"{lbl['class_label']} : {class_name}"), f_meta_box)

        if logo_decoded:
            logo_bytes, ext = logo_decoded
            ws.insert_image(
                "E1",
                f"logo.{ext}",
                {"image_data": io.BytesIO(logo_bytes), "x_scale": 0.25, "y_scale": 0.25, "x_offset": 4, "y_offset": 2, "object_position": 2},
            )

        # Table header (row 5)
        ws.set_row(5, 34)
        headers = [lbl["col_subject"], lbl["col_cc"]]
        if has_any_tp:
            headers.append(lbl["col_tp"])
        headers.extend([
            lbl["col_devoir"],
            lbl["col_total_cc"],
            lbl["col_exam"],
            lbl["col_avg"],
            lbl["col_coef"],
            lbl["col_weighted"],
            lbl["col_obs"],
        ])
        for c_idx, h_text in enumerate(headers):
            ws.write(5, c_idx, h_text, f_th)

        col_off = 1 if has_any_tp else 0
        dev_col = 2 + col_off
        sub_col = 3 + col_off
        exam_col = 4 + col_off
        avg_col = 5 + col_off
        coef_col = 6 + col_off
        weighted_col = 7 + col_off
        obs_col = 8 + col_off
        avg_col_name = xlsxwriter.utility.xl_col_to_name(avg_col)
        coef_col_name = xlsxwriter.utility.xl_col_to_name(coef_col)
        weighted_col_name = xlsxwriter.utility.xl_col_to_name(weighted_col)
        dev_col_name = xlsxwriter.utility.xl_col_to_name(dev_col)

        first_mod_row = 6
        for m_offset, key in enumerate(module_keys):
            r = first_mod_row + m_offset
            ws.set_row(r, 24)
            mod = modules[key]
            subject_label = _localize_subject(mod["subject"], lang)
            if mod["teacher"]:
                subject_label = f"{subject_label}\n({mod['teacher']})"

            cc_val, tp_val, dev_val, ex_val, obs = _classify_module_grades(grouped_grades[sid].get(key, []))
            avg_val = subject_avgs[sid][key]
            coef_val = mod["coefficient"]
            row_num = r + 1

            ws.write_string(r, 0, csv_safe_cell(subject_label), f_subject)
            if cc_val is not None:
                ws.write_number(r, 1, cc_val, f_num)
            else:
                ws.write(r, 1, "", f_num)
            if has_any_tp:
                if tp_val is not None:
                    ws.write_number(r, 2, tp_val, f_num)
                else:
                    ws.write(r, 2, "", f_num)
            if dev_val is not None:
                ws.write_number(r, dev_col, dev_val, f_num)
            else:
                ws.write(r, dev_col, "", f_num)

            # Subtotal CC (+ TP) + Devoir
            cc_parts = [v for v in (cc_val, tp_val if has_any_tp else None, dev_val) if v is not None]
            ws.write_formula(
                r,
                sub_col,
                f'=IF(COUNT(B{row_num}:{dev_col_name}{row_num})=0,"",SUM(B{row_num}:{dev_col_name}{row_num}))',
                f_num,
                value=sum(cc_parts) if cc_parts else "",
            )

            if ex_val is not None:
                ws.write_number(r, exam_col, ex_val, f_num)
            else:
                ws.write(r, exam_col, "", f_num)

            if avg_val is not None:
                ws.write_number(r, avg_col, avg_val, f_num_bold)
            else:
                ws.write(r, avg_col, "", f_num_bold)

            ws.write_number(r, coef_col, coef_val, f_coef)
            ws.write_formula(
                r,
                weighted_col,
                f'=IF(ISNUMBER({avg_col_name}{row_num}),ROUND({avg_col_name}{row_num}*{coef_col_name}{row_num},2),"")',
                f_num_bold,
                value=round(avg_val * coef_val, 2) if avg_val is not None else "",
            )
            ws.write_string(r, obs_col, csv_safe_cell(obs), f_text)

        last_mod_row = first_mod_row + max(len(module_keys) - 1, 0)
        tot_row = (first_mod_row + len(module_keys)) if module_keys else first_mod_row

        # Summary Totals Row
        ws.set_row(tot_row, 24)
        att = absences[sid]
        abs_text = lbl["absences_detail"].format(
            absences=att["absences"],
            justified=att["justified_absences"],
            lates=att["lates"],
        )
        ws.merge_range(tot_row, 0, tot_row, 2, abs_text, f_meta_box)
        ws.merge_range(tot_row, 3, tot_row, avg_col, lbl["general_total"], f_total_label)
        if module_keys:
            ws.write_formula(
                tot_row,
                coef_col,
                f'=SUMIFS({coef_col_name}{first_mod_row + 1}:{coef_col_name}{last_mod_row + 1},{avg_col_name}{first_mod_row + 1}:{avg_col_name}{last_mod_row + 1},">=0")',
                f_total_num,
                value=sum(modules[k]["coefficient"] for k in module_keys if subject_avgs[sid][k] is not None),
            )
            ws.write_formula(
                tot_row,
                weighted_col,
                f"=SUM({weighted_col_name}{first_mod_row + 1}:{weighted_col_name}{last_mod_row + 1})",
                f_total_num,
                value=round(
                    sum((subject_avgs[sid][k] or 0) * modules[k]["coefficient"] for k in module_keys if subject_avgs[sid][k] is not None),
                    2,
                ),
            )
        else:
            ws.write_number(tot_row, coef_col, 0, f_total_num)
            ws.write_number(tot_row, weighted_col, 0, f_total_num)

        ov = overall_avgs[sid]
        ws.write(tot_row, obs_col, f"{lbl['term_average']} : {ov:.2f}" if ov is not None else f"{lbl['term_average']} : —", f_total_label)

        # Average / Rank / Council / Mention rows
        r_avg = tot_row + 1
        r_notes = tot_row + 2
        r_council = tot_row + 3
        r_sanctions = tot_row + 4
        for rr in (r_avg, r_notes, r_council, r_sanctions):
            ws.set_row(rr, 22)

        rk = ranks.get(sid)
        rank_text = lbl["rank_value"].format(rank=rk, size=ranked_count) if rk else "—"
        ws.merge_range(r_avg, 0, r_avg, 2, f"{lbl['rank_col']} : {rank_text}", f_meta_box)
        ws.merge_range(
            r_avg,
            3,
            r_avg,
            avg_col,
            f"{lbl['class_average']} : {class_overall_avg:.2f}" if class_overall_avg is not None else f"{lbl['class_average']} : —",
            f_meta_box,
        )
        ws.merge_range(r_avg, coef_col, r_avg, weighted_col, lbl["term_average"], f_total_label)
        ws.write_formula(
            r_avg,
            obs_col,
            f'=IF({coef_col_name}{tot_row + 1}>0,ROUND({weighted_col_name}{tot_row + 1}/{coef_col_name}{tot_row + 1},2),"")',
            f_total_num,
            value=ov if ov is not None else "",
        )

        mention_key = mention_for(ov, mention_thresholds)
        appreciation = _appreciation_for_avg(ov, mention_key, lang)
        ws.merge_range(r_notes, 0, r_notes, last_col, f"{lbl['general_notes']} : {appreciation}", f_meta_box)
        ws.merge_range(r_council, 0, r_council, last_col, f"{lbl['council_decision']} : ", f_meta_box)
        ws.merge_range(r_sanctions, 0, r_sanctions, last_col, f"{lbl['awards_sanctions']} : ", f_meta_box)

        # Signature & footer
        r_sign = r_sanctions + 2
        r_copy = r_sign + 2
        ws.set_row(r_sign, 20)
        ws.merge_range(r_sign, 0, r_sign, 3, csv_safe_cell(lbl["issued_at"].format(city=city, date=today_str)), f_footer)
        sign_line = lbl["director_sign"].format(title=director_title)
        if director_name:
            sign_line = f"{sign_line} — {director_name}"
        ws.merge_range(r_sign, 5 + col_off, r_sign, last_col, csv_safe_cell(sign_line), f_footer)
        ws.merge_range(r_copy, 0, r_copy, last_col, lbl["single_copy_note"], f_note)

    workbook.close()
    return output.getvalue()
