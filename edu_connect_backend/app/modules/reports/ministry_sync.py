"""Algerian Ministry of National Education ("وثيقة حجز النقاط") export & bulletin import helpers."""
from __future__ import annotations

import csv
import html
from html.parser import HTMLParser
import io
import math
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

import xlsxwriter

from app.core.export_safety import (
    XLSX_MAX_COLS,
    XLSX_MAX_SHEETS,
    XLSX_MAX_TOTAL_UNCOMPRESSED_BYTES,
    csv_safe_cell,
    safe_col_index,
    safe_zip_parse_xml,
)
from app.modules.schools.excel_import import parse_flexible_date

MAX_MINISTRY_BLOCKS = 100
MAX_MINISTRY_ROWS = 5000

_REPUBLIC_LINE = "الجمهورية الجزائرية الديمقراطية الشعبية"
_MINISTRY_LINE = "وزارة التربية الوطنية"

_HEADER_PREFIXES = (
    _REPUBLIC_LINE,
    _MINISTRY_LINE,
    "مديرية التربية",
    "وثيقة حجز النقاط",
)

_ARABIC_TO_MENTION = {
    "تهنئة": "felicitations",
    "ممتاز": "felicitations",
    "تشجيع": "encouragements",
    "جيد": "encouragements",
    "لوحة الشرف": "tableau_honneur",
}


def _clean(value: object) -> str:
    return " ".join(str(value or "").strip().split())


def _norm_key(value: object) -> str:
    text = _clean(value).lstrip("\ufeff").casefold()
    text = re.sub(r"[\s_\-]+", " ", text)
    return text.strip()


def _parse_float(value: object) -> float | None:
    raw = _clean(value)
    if not raw or raw in {"-", "—", "/"}:
        return None
    raw = raw.replace(",", ".")
    try:
        parsed = float(raw)
    except ValueError:
        return None
    if not math.isfinite(parsed):
        return None
    return parsed


def _bounded_avg(value: float | None) -> float | None:
    if value is None or not math.isfinite(value) or value < 0.0 or value > 20.0:
        return None
    return round(value, 2)


def _bounded_coef(value: float | None) -> float:
    if value is None or not math.isfinite(value) or value <= 0.0 or value > 100.0:
        return 1.0
    return value


def _parse_int(value: object) -> int | None:
    raw = _clean(value)
    if not raw or raw in {"-", "—"}:
        return None
    match = re.search(r"\d+", raw)
    if not match:
        return None
    try:
        return int(match.group(0))
    except ValueError:
        return None


def _decode_text_upload(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1256", "windows-1256", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _read_xlsx_sheets_raw(content: bytes, *, max_rows_per_sheet: int = 5000) -> list[tuple[str, list[list[str]]]]:
    """Read every worksheet of an .xlsx file as raw 2D string grids."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ValueError("Fichier Excel (.xlsx) invalide.") from exc

    budget = [XLSX_MAX_TOTAL_UNCOMPRESSED_BYTES]
    with archive:
        names = archive.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_root = safe_zip_parse_xml(archive, "xl/sharedStrings.xml", remaining_budget=budget)
            for si in ss_root:
                if si.tag.endswith("si"):
                    shared.append("".join(si.itertext()))

        sheet_names: list[str] = []
        if "xl/workbook.xml" in names:
            wb_root = safe_zip_parse_xml(archive, "xl/workbook.xml", remaining_budget=budget)
            sheet_names = [
                el.attrib.get("name", f"Sheet{idx + 1}")
                for idx, el in enumerate(el for el in wb_root.iter() if el.tag.endswith("}sheet") or el.tag == "sheet")
            ]

        sheet_paths = sorted(
            name
            for name in names
            if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
        )
        if not sheet_paths:
            raise ValueError("Aucune feuille Excel trouvee dans le classeur.")
        if len(sheet_paths) > XLSX_MAX_SHEETS:
            raise ValueError(f"Trop de feuilles Excel dans le classeur (max {XLSX_MAX_SHEETS}).")

        sheets: list[tuple[str, list[list[str]]]] = []
        for idx, sheet_path in enumerate(sheet_paths):
            root = safe_zip_parse_xml(archive, sheet_path, remaining_budget=budget)
            rows: list[list[str]] = []
            for row_el in root.iter():
                if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                    continue
                row_map: dict[int, str] = {}
                max_col = -1
                for cell in row_el:
                    if not (cell.tag.endswith("}c") or cell.tag == "c"):
                        continue
                    ref = cell.attrib.get("r", "")
                    if ref:
                        col_idx = safe_col_index(ref, max_cols=XLSX_MAX_COLS)
                        if col_idx is None:
                            continue
                    else:
                        col_idx = max_col + 1
                        if col_idx >= XLSX_MAX_COLS:
                            continue
                    max_col = max(max_col, col_idx)
                    cell_type = cell.attrib.get("t", "")
                    val = ""
                    if cell_type == "inlineStr":
                        for child in cell:
                            if child.tag.endswith("}is") or child.tag == "is":
                                val = "".join(child.itertext())
                                break
                    else:
                        v_el = next((c for c in cell if c.tag.endswith("}v") or c.tag == "v"), None)
                        raw_val = v_el.text if v_el is not None and v_el.text is not None else ""
                        if cell_type == "s" and raw_val.isdigit():
                            s_idx = int(raw_val)
                            val = shared[s_idx] if 0 <= s_idx < len(shared) else ""
                        else:
                            val = raw_val
                    row_map[col_idx] = val.strip()
                if max_col >= 0:
                    row_vals = [row_map.get(i, "") for i in range(max_col + 1)]
                    if any(cell for cell in row_vals):
                        rows.append(row_vals)
                        if len(rows) > max_rows_per_sheet:
                            break
            name = sheet_names[idx] if idx < len(sheet_names) else f"Sheet{idx + 1}"
            sheets.append((name, rows))
    return sheets


class _HtmlTableRowParser(HTMLParser):
    def __init__(self, *, max_rows: int = MAX_MINISTRY_ROWS, max_cols: int = XLSX_MAX_COLS) -> None:
        super().__init__(convert_charrefs=True)
        self.max_rows = max_rows
        self.max_cols = max_cols
        self.rows: list[list[str]] = []
        self._in_row = False
        self._in_cell = False
        self._current_row: list[str] = []
        self._current_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._in_row = True
            self._current_row = []
        elif t in {"td", "th"} and self._in_row and len(self._current_row) < self.max_cols:
            self._in_cell = True
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"td", "th"} and self._in_cell:
            self._in_cell = False
            self._current_row.append(_clean("".join(self._current_cell)))
            self._current_cell = []
        elif t == "tr" and self._in_row:
            self._in_row = False
            if any(self._current_row) and len(self.rows) < self.max_rows:
                self.rows.append(self._current_row)
            self._current_row = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)


def _read_html_xls_rows(text: str, *, max_rows: int = MAX_MINISTRY_ROWS) -> list[list[str]]:
    """Parse HTML-table .xls exports occasionally produced by Algerian portals."""
    parser = _HtmlTableRowParser(max_rows=max_rows, max_cols=XLSX_MAX_COLS)
    parser.feed(text)
    parser.close()
    return parser.rows


def _read_csv_raw_rows(content: bytes, *, max_rows: int = MAX_MINISTRY_ROWS * 2) -> list[list[str]]:
    decoded = _decode_text_upload(content)
    stripped = decoded.lstrip()
    if stripped.lower().startswith("<html") or stripped.lower().startswith("<table"):
        return _read_html_xls_rows(decoded, max_rows=max_rows)
    try:
        dialect = csv.Sniffer().sniff(decoded[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows: list[list[str]] = []
    for row in csv.reader(io.StringIO(decoded), dialect=dialect):
        if any(_clean(c) for c in row):
            rows.append(row[:XLSX_MAX_COLS])
            if len(rows) >= max_rows:
                break
    return rows


def _read_tabular_sheets(content: bytes, filename: str | None = None) -> list[tuple[str, list[list[str]]]]:
    lower = (filename or "").lower()
    if lower.endswith(".xlsx") or content[:4] == b"PK\x03\x04":
        return _read_xlsx_sheets_raw(content)
    return [("Sheet1", _read_csv_raw_rows(content))]


# ─── Export to Ministry Format ("وثيقة حجز النقاط") ───────────────────────────

@dataclass
class MinistryExportRow:
    matricule: str
    nom: str
    prenom: str
    date_n: str
    c01: float | None = None
    c02: float | None = None
    c03: float | None = None
    c09: float | None = None
    obs: str = ""
    cons: str = ""


@dataclass
class MinistryExportBlock:
    directorate: str
    school_name: str
    semester_label: str
    academic_year: str
    class_name: str
    subject_name: str
    class_code: str
    term_code: str
    subject_code: str
    school_code: str
    include_tp: bool
    rows: list[MinistryExportRow] = field(default_factory=list)


def _format_num_csv(value: float | None) -> str:
    if value is None:
        return ""
    return f"{round(value, 2):.2f}".rstrip("0").rstrip(".") if float(value).is_integer() else f"{round(value, 2):.2f}"


def build_ministry_grade_sheet_csv(blocks: list[MinistryExportBlock]) -> bytes:
    """Render one or more class blocks in the exact Ministry CSV format."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter=",", lineterminator="\n")

    for block in blocks:
        col_count = 10 if block.include_tp else 9
        pad = [""] * (col_count - 1)
        title = (
            f"وثيقة حجز النقاط  الخاصة بـ:{block.semester_label} "
            f"السنة الدراسية : {block.academic_year}  "
            f"الفوج التربوي : {block.class_name} مادة : {block.subject_name}"
        )
        writer.writerow([_REPUBLIC_LINE, *pad])
        writer.writerow([_MINISTRY_LINE, *pad])
        writer.writerow([csv_safe_cell(block.directorate), *pad])
        writer.writerow([csv_safe_cell(block.school_name), *pad])
        writer.writerow([csv_safe_cell(title), *pad])
        writer.writerow([
            csv_safe_cell(block.class_code),
            csv_safe_cell(block.term_code),
            csv_safe_cell(block.subject_code),
            csv_safe_cell(block.school_code),
            *([""] * (col_count - 4)),
        ])
        if block.include_tp:
            writer.writerow(["matricule", "nom", "prenom", "date_n", "01", "02", "03", "09", "obs", "cons"])
            writer.writerow([
                "رقم التعريف",
                "اللقب",
                "الاسم",
                "تاريخ الميلاد",
                "التقييم المستمر /20",
                "أعمال تطبيقية أو تعبير شفوي /20",
                "معدل الفروض /20",
                "الاختبار /20",
                "التقديرات",
                "الارشادات",
            ])
        else:
            writer.writerow(["matricule", "nom", "prenom", "date_n", "01", "03", "09", "obs", "cons"])
            writer.writerow([
                "رقم التعريف",
                "اللقب",
                "الاسم",
                "تاريخ الميلاد",
                "التقييم المستمر /20",
                "معدل الفروض /20",
                "الاختبار /20",
                "التقديرات",
                "الارشادات",
            ])

        for row in block.rows:
            values = [
                csv_safe_cell(row.matricule),
                csv_safe_cell(row.nom),
                csv_safe_cell(row.prenom),
                csv_safe_cell(row.date_n),
                _format_num_csv(row.c01),
            ]
            if block.include_tp:
                values.append(_format_num_csv(row.c02))
            values.extend([
                _format_num_csv(row.c03),
                _format_num_csv(row.c09),
                csv_safe_cell(row.obs),
                csv_safe_cell(row.cons),
            ])
            writer.writerow(values)

    return output.getvalue().encode("utf-8-sig")


def build_ministry_grade_sheet_xlsx(blocks: list[MinistryExportBlock]) -> bytes:
    """Render one or more class blocks as an Excel (.xlsx) workbook matching the Ministry template."""
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False})

    font_name = "Arial"
    f_banner = workbook.add_format({"font_name": font_name, "font_size": 11, "bold": True, "align": "center", "valign": "vcenter"})
    f_title = workbook.add_format({"font_name": font_name, "font_size": 10, "bold": True, "align": "right", "valign": "vcenter", "bg_color": "#EEF3F8", "border": 1})
    f_code = workbook.add_format({"font_name": font_name, "font_size": 9, "bold": True, "align": "center", "valign": "vcenter", "bg_color": "#F8FAFC", "border": 1, "num_format": "@"})
    f_tech = workbook.add_format({"font_name": font_name, "font_size": 9, "bold": True, "align": "center", "valign": "vcenter", "bg_color": "#DCE6F1", "border": 1})
    f_th = workbook.add_format({"font_name": font_name, "font_size": 9, "bold": True, "align": "center", "valign": "vcenter", "bg_color": "#1E3A5F", "font_color": "#FFFFFF", "border": 1, "text_wrap": True})
    f_text = workbook.add_format({"font_name": font_name, "font_size": 10, "align": "right", "valign": "vcenter", "border": 1})
    f_matricule = workbook.add_format({"font_name": font_name, "font_size": 10, "align": "center", "valign": "vcenter", "border": 1, "num_format": "@"})
    f_num = workbook.add_format({"font_name": font_name, "font_size": 10, "align": "center", "valign": "vcenter", "border": 1, "num_format": "0.00"})

    ws = workbook.add_worksheet("حجز النقاط")
    ws.right_to_left()
    ws.set_landscape()
    ws.set_paper(9)

    max_cols = max((10 if b.include_tp else 9) for b in blocks) if blocks else 10
    ws.set_column(0, 0, 20)  # matricule
    ws.set_column(1, 1, 18)  # nom
    ws.set_column(2, 2, 18)  # prenom
    ws.set_column(3, 3, 13)  # date_n
    for col_idx in range(4, max_cols - 2):
        ws.set_column(col_idx, col_idx, 16)
    ws.set_column(max_cols - 2, max_cols - 1, 22)

    cur_row = 0
    for block in blocks:
        col_count = 10 if block.include_tp else 9
        last_col = col_count - 1
        title = (
            f"وثيقة حجز النقاط  الخاصة بـ:{block.semester_label} "
            f"السنة الدراسية : {block.academic_year}  "
            f"الفوج التربوي : {block.class_name} مادة : {block.subject_name}"
        )

        for banner_line in (_REPUBLIC_LINE, _MINISTRY_LINE, block.directorate, block.school_name):
            ws.set_row(cur_row, 20)
            ws.merge_range(cur_row, 0, cur_row, last_col, csv_safe_cell(banner_line), f_banner)
            cur_row += 1

        ws.set_row(cur_row, 24)
        ws.merge_range(cur_row, 0, cur_row, last_col, csv_safe_cell(title), f_title)
        cur_row += 1

        ws.set_row(cur_row, 20)
        codes = [block.class_code, block.term_code, block.subject_code, block.school_code]
        for idx in range(col_count):
            ws.write_string(cur_row, idx, csv_safe_cell(codes[idx]) if idx < len(codes) else "", f_code)
        cur_row += 1

        tech_headers = ["matricule", "nom", "prenom", "date_n", "01"]
        ar_headers = [
            "رقم التعريف",
            "اللقب",
            "الاسم",
            "تاريخ الميلاد",
            "التقييم المستمر /20",
        ]
        if block.include_tp:
            tech_headers.append("02")
            ar_headers.append("أعمال تطبيقية أو تعبير شفوي /20")
        tech_headers.extend(["03", "09", "obs", "cons"])
        ar_headers.extend(["معدل الفروض /20", "الاختبار /20", "التقديرات", "الارشادات"])

        ws.set_row(cur_row, 18)
        for idx, val in enumerate(tech_headers):
            ws.write_string(cur_row, idx, val, f_tech)
        cur_row += 1

        ws.set_row(cur_row, 28)
        for idx, val in enumerate(ar_headers):
            ws.write_string(cur_row, idx, val, f_th)
        cur_row += 1

        for row in block.rows:
            ws.set_row(cur_row, 20)
            ws.write_string(cur_row, 0, csv_safe_cell(row.matricule), f_matricule)
            ws.write_string(cur_row, 1, csv_safe_cell(row.nom), f_text)
            ws.write_string(cur_row, 2, csv_safe_cell(row.prenom), f_text)
            ws.write_string(cur_row, 3, csv_safe_cell(row.date_n), f_matricule)

            grade_cols: list[float | None] = [row.c01]
            if block.include_tp:
                grade_cols.append(row.c02)
            grade_cols.extend([row.c03, row.c09])

            for g_off, val in enumerate(grade_cols):
                col = 4 + g_off
                if val is not None:
                    ws.write_number(cur_row, col, round(val, 2), f_num)
                else:
                    ws.write_string(cur_row, col, "", f_num)

            obs_col = 4 + len(grade_cols)
            ws.write_string(cur_row, obs_col, csv_safe_cell(row.obs), f_text)
            ws.write_string(cur_row, obs_col + 1, csv_safe_cell(row.cons), f_text)
            cur_row += 1

    workbook.close()
    return output.getvalue()


# ─── Import Ministry "وثيقة حجز النقاط" (Students + Optional Grades) ───────────

@dataclass
class ParsedMinistryRow:
    matricule: str
    nom: str
    prenom: str
    date_of_birth: date | None
    c01: float | None = None
    c02: float | None = None
    c03: float | None = None
    c09: float | None = None
    obs: str = ""
    cons: str = ""


@dataclass
class ParsedMinistryBlock:
    directorate: str
    school_name: str
    semester_label: str
    academic_year: str
    class_label: str
    subject_label: str
    class_code: str
    term_code: str
    subject_code: str
    school_code: str
    has_tp: bool
    rows: list[ParsedMinistryRow] = field(default_factory=list)


def _extract_meta_from_line5(text: str) -> tuple[str, str, str, str]:
    """Parse line 5: semester, academic_year, class_label, subject_label."""
    semester_label = ""
    academic_year = ""
    class_label = ""
    subject_label = ""

    m_sem = re.search(r"الخاصة بـ\s*:\s*(.+?)\s+السنة الدراسية", text)
    if m_sem:
        semester_label = _clean(m_sem.group(1))
    m_year = re.search(r"السنة الدراسية\s*:\s*([0-9]{4}\s*[-/]\s*[0-9]{4})", text)
    if m_year:
        academic_year = _clean(m_year.group(1)).replace(" ", "")
    m_cls = re.search(r"الفوج التربوي\s*:\s*(.+?)\s+مادة\s*:", text)
    if m_cls:
        class_label = _clean(m_cls.group(1))
    m_sub = re.search(r"مادة\s*:\s*(.+)$", text)
    if m_sub:
        subject_label = _clean(m_sub.group(1))
    return semester_label, academic_year, class_label, subject_label


def parse_ministry_grade_sheet(content: bytes, filename: str | None = None) -> list[ParsedMinistryBlock]:
    """Parse a Ministry 'وثيقة حجز النقاط' CSV or Excel (.xlsx) file with 1 or more stacked blocks."""
    sheets = _read_tabular_sheets(content, filename)
    all_rows: list[list[str]] = []
    for _name, rows in sheets:
        all_rows.extend(rows)

    blocks: list[ParsedMinistryBlock] = []
    current_meta: list[str] = []
    current_codes: list[str] = []
    tech_headers: list[str] = []
    current_block: ParsedMinistryBlock | None = None
    total_student_rows = 0

    for raw_row in all_rows:
        cells = [_clean(c) for c in raw_row]
        if not any(cells):
            continue
        first = cells[0]

        if first == _REPUBLIC_LINE:
            if current_block is not None:
                blocks.append(current_block)
                if len(blocks) >= MAX_MINISTRY_BLOCKS:
                    raise ValueError(f"Au plus {MAX_MINISTRY_BLOCKS} blocs par fichier.")
                current_block = None
            current_meta = [first]
            current_codes = []
            tech_headers = []
            continue

        if current_meta and not tech_headers:
            if first.lower() == "matricule":
                tech_headers = [c.lower() for c in cells]
                directorate = current_meta[2] if len(current_meta) > 2 else ""
                school_name = current_meta[3] if len(current_meta) > 3 else ""
                line5 = current_meta[4] if len(current_meta) > 4 else ""
                sem_lbl, acad_yr, cls_lbl, sub_lbl = _extract_meta_from_line5(line5)
                current_block = ParsedMinistryBlock(
                    directorate=directorate,
                    school_name=school_name,
                    semester_label=sem_lbl,
                    academic_year=acad_yr,
                    class_label=cls_lbl or (current_codes[0] if current_codes else ""),
                    subject_label=sub_lbl,
                    class_code=current_codes[0] if len(current_codes) > 0 else "",
                    term_code=current_codes[1] if len(current_codes) > 1 else "",
                    subject_code=current_codes[2] if len(current_codes) > 2 else "",
                    school_code=current_codes[3] if len(current_codes) > 3 else "",
                    has_tp="02" in tech_headers,
                )
                continue

            if len(current_meta) >= 5 and not current_codes and re.fullmatch(r"[A-Za-z0-9]{4,}", first):
                current_codes = cells
            else:
                current_meta.append(first)
            continue

        if current_block is not None:
            # Skip Arabic header line ("رقم التعريف")
            if first in {"رقم التعريف", "رقم التسجيل"} or "اللقب" in cells[:3]:
                continue
            row_map = {tech_headers[i]: (cells[i] if i < len(cells) else "") for i in range(len(tech_headers)) if tech_headers[i]}
            matricule = row_map.get("matricule", "")
            nom = row_map.get("nom", "")
            prenom = row_map.get("prenom", "")
            if not (matricule or nom or prenom):
                continue
            total_student_rows += 1
            if total_student_rows > MAX_MINISTRY_ROWS:
                raise ValueError(f"Au plus {MAX_MINISTRY_ROWS} lignes d'eleves par fichier.")
            current_block.rows.append(
                ParsedMinistryRow(
                    matricule=matricule,
                    nom=nom,
                    prenom=prenom,
                    date_of_birth=parse_flexible_date(row_map.get("date_n")),
                    c01=_parse_float(row_map.get("01")),
                    c02=_parse_float(row_map.get("02")) if current_block.has_tp else None,
                    c03=_parse_float(row_map.get("03")),
                    c09=_parse_float(row_map.get("09")),
                    obs=row_map.get("obs", ""),
                    cons=row_map.get("cons", ""),
                )
            )

    if current_block is not None:
        blocks.append(current_block)
    return blocks


# ─── 1-Click Import of Received Ministry Bulletins by Matricule ───────────────

@dataclass
class ParsedBulletinSubject:
    subject: str
    coefficient: float = 1.0
    average: float | None = None
    c01: float | None = None
    c02: float | None = None
    c03: float | None = None
    c09: float | None = None
    observation: str = ""


@dataclass
class ParsedMinistryBulletin:
    matricule: str
    student_name: str = ""
    class_name: str = ""
    overall_average: float | None = None
    rank: int | None = None
    class_size: int | None = None
    absences: int = 0
    justified_absences: int = 0
    lates: int = 0
    appreciation: str = ""
    council_decision: str = ""
    mention: str | None = None
    subjects: list[ParsedBulletinSubject] = field(default_factory=list)


_MATRICULE_KEYS = {
    "matricule",
    "رقم التعريف",
    "رقم التلميذ",
    "رقم التسجيل",
    "id eleve",
    "student number",
    "student id",
    "code eleve",
}
_NAME_KEYS = {
    "لقب واسم التلميذ(ة)",
    "اللقب والاسم",
    "الاسم واللقب",
    "nom et prenom",
    "nom et prénom",
    "full name",
    "eleve",
    "التلميذ",
}
_LAST_NAME_KEYS = {"nom", "اللقب"}
_FIRST_NAME_KEYS = {"prenom", "prénom", "الاسم"}
_CLASS_KEYS = {"القسم", "الفوج", "الفوج التربوي", "classe", "class"}
_SUBJECT_KEYS = {"المادة", "المواد", "المواد (والأساتذة)", "matiere", "matières", "subject", "subjects"}
_SUB_AVG_KEYS = {"معدل المادة /20", "معدل المادة", "المعدل الفصلي / 20", "المعدل الفصلي /20", "moyenne /20", "moyenne matiere", "subject avg /20"}
_COEF_KEYS = {"المعامل", "معامل المادة", "coefficient", "coeff."}
_OVERALL_KEYS = {"المعدل العام /20", "المعدل العام / 20", "المعدل العام", "المعدل الفصلي العام", "moyenne generale /20", "moyenne générale /20", "moyenne generale", "general average /20"}
_RANK_KEYS = {"الرتبة", "rang", "rank"}
_ABS_KEYS = {"الغيابات", "عدد الغيابات", "absences"}
_OBS_KEYS = {"التقديرات", "التقدير", "الملاحظات", "الملاحظات التربوية", "التقييم", "التقدير / الملاحظة", "appreciation", "observations"}
_COUNCIL_KEYS = {"قرار مجلس القسم", "الارشادات", "decision du conseil", "cons", "conseil"}


def _mention_from_appreciation(text: str, avg: float | None) -> str | None:
    norm = _norm_key(text)
    for token, mention in _ARABIC_TO_MENTION.items():
        if token in norm:
            return mention
    if "felicitation" in norm or "félicitation" in norm or "congratulation" in norm:
        return "felicitations"
    if "encouragement" in norm:
        return "encouragements"
    if "honneur" in norm or "honor" in norm:
        return "tableau_honneur"
    if avg is not None:
        if avg >= 16.0:
            return "felicitations"
        if avg >= 14.0:
            return "encouragements"
        if avg >= 12.0:
            return "tableau_honneur"
    return None


def _find_col(headers: list[str], candidates: set[str]) -> int | None:
    for idx, h in enumerate(headers):
        if _norm_key(h) in candidates:
            return idx
    for idx, h in enumerate(headers):
        nh = _norm_key(h)
        if any(cand in nh for cand in candidates if len(cand) >= 4):
            return idx
    return None


def _parse_individual_sheet(rows: list[list[str]]) -> ParsedMinistryBulletin | None:
    """Try to parse a single-student individual bulletin worksheet."""
    matricule = ""
    student_name = ""
    class_name = ""
    overall_average: float | None = None
    rank: int | None = None
    class_size: int | None = None
    appreciation = ""
    council_decision = ""

    header_row_idx: int | None = None
    for r_idx, row in enumerate(rows):
        joined = " ".join(_clean(c) for c in row if _clean(c))
        norm_row = [_norm_key(c) for c in row]

        # Extract key:value pairs in header/footer cells
        for cell in row:
            c_clean = _clean(cell)
            if not c_clean:
                continue
            for prefix in ("رقم التعريف", "رقم التلميذ", "matricule", "student id"):
                m = re.search(rf"{re.escape(prefix)}\s*[:：]\s*([A-Za-z0-9\-]+)", c_clean, re.IGNORECASE)
                if m and m.group(1) not in {"-", "—"}:
                    matricule = m.group(1)
            for prefix in ("اللقب والاسم", "nom et prénom", "nom et prenom", "full name"):
                m = re.search(rf"{re.escape(prefix)}\s*[:：]\s*(.+)$", c_clean, re.IGNORECASE)
                if m:
                    student_name = _clean(m.group(1))
            for prefix in ("القسم", "classe", "class"):
                m = re.search(rf"{re.escape(prefix)}\s*[:：]\s*(.+)$", c_clean, re.IGNORECASE)
                if m:
                    class_name = _clean(m.group(1))
            for prefix in ("المعدل الفصلي", "المعدل العام", "moyenne générale", "moyenne generale", "general average"):
                m = re.search(rf"{re.escape(prefix)}[^:：]*[:：]\s*([0-9]+(?:[.,][0-9]+)?)", c_clean, re.IGNORECASE)
                if m:
                    overall_average = _parse_float(m.group(1))
            for prefix in ("الرتبة", "rang", "rank"):
                m = re.search(rf"{re.escape(prefix)}\s*[:：]\s*(\d+)\s*(?:/|من)\s*(\d+)", c_clean, re.IGNORECASE)
                if m:
                    rank = int(m.group(1))
                    class_size = int(m.group(2))
            for prefix in ("ملاحظات عامة", "appréciation générale", "appreciation generale"):
                m = re.search(rf"{re.escape(prefix)}\s*[:：]\s*(.+)$", c_clean, re.IGNORECASE)
                if m:
                    appreciation = _clean(m.group(1))
            for prefix in ("قرار مجلس القسم", "décision du conseil", "decision du conseil"):
                m = re.search(rf"{re.escape(prefix)}\s*[:：]\s*(.+)$", c_clean, re.IGNORECASE)
                if m:
                    council_decision = _clean(m.group(1))

        if header_row_idx is None and _find_col(norm_row, _SUBJECT_KEYS) is not None and (
            _find_col(norm_row, _SUB_AVG_KEYS) is not None or _find_col(norm_row, {"المعدل", "moyenne"}) is not None
        ):
            header_row_idx = r_idx

        # Also catch right-adjacent overall average cell
        if overall_average is None and any(k in _norm_key(joined) for k in ("المعدل الفصلي", "المعدل العام", "moyenne generale")):
            for val in reversed(row):
                num = _parse_float(val)
                if num is not None and 0 <= num <= 20:
                    overall_average = num
                    break

    if not matricule or header_row_idx is None:
        return None

    headers = rows[header_row_idx]
    sub_col = _find_col(headers, _SUBJECT_KEYS)
    avg_col = _find_col(headers, _SUB_AVG_KEYS | {"المعدل", "moyenne"})
    coef_col = _find_col(headers, _COEF_KEYS)
    obs_col = _find_col(headers, _OBS_KEYS)
    if sub_col is None or avg_col is None:
        return None

    subjects: list[ParsedBulletinSubject] = []
    for row in rows[header_row_idx + 1 :]:
        sub_name = _clean(row[sub_col] if sub_col < len(row) else "")
        if not sub_name:
            continue
        norm_sub = _norm_key(sub_name)
        if any(stop in norm_sub for stop in ("المجموع", "total", "عدد الغيابات", "absences", "الرتبة", "rank")):
            break
        avg_val = _bounded_avg(_parse_float(row[avg_col] if avg_col < len(row) else ""))
        coef_val = _bounded_coef(_parse_float(row[coef_col] if coef_col is not None and coef_col < len(row) else ""))
        obs_val = _clean(row[obs_col] if obs_col is not None and obs_col < len(row) else "")
        if avg_val is not None:
            subjects.append(
                ParsedBulletinSubject(
                    subject=sub_name.split("\n", 1)[0].strip(),
                    coefficient=coef_val,
                    average=avg_val,
                    observation=obs_val,
                )
            )

    overall_average = _bounded_avg(overall_average)
    if not subjects and overall_average is None:
        return None

    return ParsedMinistryBulletin(
        matricule=matricule,
        student_name=student_name,
        class_name=class_name,
        overall_average=overall_average,
        rank=rank,
        class_size=class_size,
        appreciation=appreciation,
        council_decision=council_decision,
        mention=_mention_from_appreciation(appreciation or council_decision, overall_average),
        subjects=subjects,
    )


def parse_ministry_bulletins(content: bytes, filename: str | None = None) -> list[ParsedMinistryBulletin]:
    """Parse received Ministry bulletins (CSV or Excel .xlsx/.xls) keyed by student matricule.

    Supports:
    - Individual per-student worksheets in an .xlsx workbook
    - Long/detailed table (1 row per student+subject, e.g. kashf_nokat / Ministry detailed export)
    - Wide class summary table (1 row per student with overall average, rank, absences & subject columns)
    """
    sheets = _read_tabular_sheets(content, filename)

    # 1. Check multi-sheet individual student transcripts
    if len(sheets) > 1:
        individual_cards: list[ParsedMinistryBulletin] = []
        for _sheet_name, rows in sheets:
            card = _parse_individual_sheet(rows)
            if card is not None:
                individual_cards.append(card)
        if individual_cards:
            return individual_cards

    # 2. Check tabular summary / long format on the main sheet
    all_rows = sheets[0][1] if sheets else []
    if len(sheets) == 1:
        single_card = _parse_individual_sheet(all_rows)
        if single_card is not None:
            return [single_card]

    header_idx: int | None = None
    for idx, row in enumerate(all_rows[:25]):
        if _find_col(row, _MATRICULE_KEYS) is not None:
            header_idx = idx
            break
    if header_idx is None:
        raise ValueError("Colonne matricule / رقم التعريف introuvable dans le fichier.")

    headers = all_rows[header_idx]
    data_start = header_idx + 1

    # Detect optional coefficient sub-row (like excel_export summary sheet row 5)
    coef_row: list[str] | None = None
    if data_start < len(all_rows):
        first_sub_norm = [_norm_key(c) for c in all_rows[data_start]]
        if any(k in first_sub_norm for k in ("المعامل", "coefficient", "رقم التعريف")):
            coef_row = all_rows[data_start]
            data_start += 1

    mat_col = _find_col(headers, _MATRICULE_KEYS)
    assert mat_col is not None
    name_col = _find_col(headers, _NAME_KEYS)
    last_col = _find_col(headers, _LAST_NAME_KEYS)
    first_col = _find_col(headers, _FIRST_NAME_KEYS)
    class_col = _find_col(headers, _CLASS_KEYS)
    sub_col = _find_col(headers, _SUBJECT_KEYS)
    sub_avg_col = _find_col(headers, _SUB_AVG_KEYS)
    coef_col = _find_col(headers, _COEF_KEYS)
    overall_col = _find_col(headers, _OVERALL_KEYS)
    rank_col = _find_col(headers, _RANK_KEYS)
    abs_col = _find_col(headers, _ABS_KEYS)
    obs_col = _find_col(headers, _OBS_KEYS)
    council_col = _find_col(headers, _COUNCIL_KEYS)

    c01_col = _find_col(headers, {"01", "التقييم المستمر /20", "التقييم المستمر"})
    c02_col = _find_col(headers, {"02", "أعمال تطبيقية أو تعبير شفوي /20"})
    c03_col = _find_col(headers, {"03", "معدل الفروض /20", "الفرض الأول /20"})
    c09_col = _find_col(headers, {"09", "الاختبار /20", "الاختبار /40"})

    # Long format (repeated matricule rows, 1 row per subject)
    if sub_col is not None:
        grouped: dict[str, ParsedMinistryBulletin] = {}
        for row in all_rows[data_start:]:
            matricule = _clean(row[mat_col] if mat_col < len(row) else "")
            if not matricule or matricule in {"-", "—"}:
                continue
            card = grouped.get(matricule)
            if card is None:
                if name_col is not None and name_col < len(row):
                    s_name = _clean(row[name_col])
                else:
                    s_name = " ".join(
                        p for p in [
                            _clean(row[first_col]) if first_col is not None and first_col < len(row) else "",
                            _clean(row[last_col]) if last_col is not None and last_col < len(row) else "",
                        ] if p
                    )
                ov = _bounded_avg(_parse_float(row[overall_col])) if overall_col is not None and overall_col < len(row) else None
                rk = _parse_int(row[rank_col]) if rank_col is not None and rank_col < len(row) else None
                abs_count = _parse_int(row[abs_col]) if abs_col is not None and abs_col < len(row) else 0
                app = _clean(row[obs_col]) if obs_col is not None and obs_col < len(row) else ""
                c_dec = _clean(row[council_col]) if council_col is not None and council_col < len(row) else ""
                card = ParsedMinistryBulletin(
                    matricule=matricule,
                    student_name=s_name,
                    class_name=_clean(row[class_col]) if class_col is not None and class_col < len(row) else "",
                    overall_average=ov,
                    rank=rk,
                    absences=abs_count or 0,
                    appreciation=app,
                    council_decision=c_dec,
                    mention=_mention_from_appreciation(app or c_dec, ov),
                )
                grouped[matricule] = card

            sub_name = _clean(row[sub_col] if sub_col < len(row) else "")
            if sub_name:
                s_avg = _bounded_avg(_parse_float(row[sub_avg_col])) if sub_avg_col is not None and sub_avg_col < len(row) else None
                s_coef = _bounded_coef(_parse_float(row[coef_col])) if coef_col is not None and coef_col < len(row) else 1.0
                card.subjects.append(
                    ParsedBulletinSubject(
                        subject=sub_name,
                        coefficient=s_coef,
                        average=s_avg,
                        c01=_bounded_avg(_parse_float(row[c01_col])) if c01_col is not None and c01_col < len(row) else None,
                        c02=_bounded_avg(_parse_float(row[c02_col])) if c02_col is not None and c02_col < len(row) else None,
                        c03=_bounded_avg(_parse_float(row[c03_col])) if c03_col is not None and c03_col < len(row) else None,
                        c09=_bounded_avg(_parse_float(row[c09_col])) if c09_col is not None and c09_col < len(row) else None,
                        observation=_clean(row[obs_col]) if obs_col is not None and obs_col < len(row) else "",
                    )
                )
        results = list(grouped.values())
        ranked_total = sum(1 for c in results if c.rank is not None)
        for c in results:
            if c.class_size is None:
                c.class_size = ranked_total or len(results)
        return results

    # Wide format (1 row per student, subject columns between fixed metadata and tail columns)
    known_non_subject_cols = {
        idx
        for idx in (
            mat_col,
            name_col,
            last_col,
            first_col,
            class_col,
            overall_col,
            rank_col,
            abs_col,
            obs_col,
            council_col,
            _find_col(headers, {"الرقم", "n°", "#"}),
            _find_col(headers, {"تاريخ الازدياد", "تاريخ الميلاد", "date de naissance", "date of birth", "date_n"}),
        )
        if idx is not None
    }
    subject_cols = [
        idx
        for idx, h in enumerate(headers)
        if idx not in known_non_subject_cols and _clean(h)
    ]

    wide_results: list[ParsedMinistryBulletin] = []
    for row in all_rows[data_start:]:
        matricule = _clean(row[mat_col] if mat_col < len(row) else "")
        if not matricule or matricule in {"-", "—"}:
            continue
        if name_col is not None and name_col < len(row):
            s_name = _clean(row[name_col])
        else:
            s_name = " ".join(
                p for p in [
                    _clean(row[first_col]) if first_col is not None and first_col < len(row) else "",
                    _clean(row[last_col]) if last_col is not None and last_col < len(row) else "",
                ] if p
            )
        if any(stop in _norm_key(s_name) for stop in ("معدل القسم", "أعلى معدل", "أدنى معدل", "moyenne de la classe", "class average")):
            continue

        ov = _bounded_avg(_parse_float(row[overall_col])) if overall_col is not None and overall_col < len(row) else None
        rk = _parse_int(row[rank_col]) if rank_col is not None and rank_col < len(row) else None
        abs_count = _parse_int(row[abs_col]) if abs_col is not None and abs_col < len(row) else 0
        app = _clean(row[obs_col]) if obs_col is not None and obs_col < len(row) else ""
        c_dec = _clean(row[council_col]) if council_col is not None and council_col < len(row) else ""

        subjects: list[ParsedBulletinSubject] = []
        for idx in subject_cols:
            val = _bounded_avg(_parse_float(row[idx] if idx < len(row) else ""))
            if val is None:
                continue
            coef = _bounded_coef(_parse_float(coef_row[idx]) if coef_row and idx < len(coef_row) else None)
            subjects.append(ParsedBulletinSubject(subject=_clean(headers[idx]), coefficient=coef, average=val))

        if ov is None and not subjects:
            continue
        wide_results.append(
            ParsedMinistryBulletin(
                matricule=matricule,
                student_name=s_name,
                class_name=_clean(row[class_col]) if class_col is not None and class_col < len(row) else "",
                overall_average=ov,
                rank=rk,
                absences=abs_count or 0,
                appreciation=app,
                council_decision=c_dec,
                mention=_mention_from_appreciation(app or c_dec, ov),
                subjects=subjects,
            )
        )

    ranked_total = sum(1 for c in wide_results if c.rank is not None)
    for c in wide_results:
        if c.class_size is None:
            c.class_size = ranked_total or len(wide_results)
    return wide_results
