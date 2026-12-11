"""Helpers for reading .xlsx student spreadsheets and writing .xlsx import templates."""
from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime, timedelta
from xml.etree import ElementTree as ET

import xlsxwriter

from app.core.export_safety import (
    XLSX_MAX_COLS,
    XLSX_MAX_TOTAL_UNCOMPRESSED_BYTES,
    csv_safe_cell,
    safe_col_index,
    safe_zip_parse_xml,
)

_EXCEL_EPOCH = date(1899, 12, 30)


def _xml_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return "".join(element.itertext())


def _parse_shared_strings(archive: zipfile.ZipFile, *, budget: list[int]) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = safe_zip_parse_xml(archive, "xl/sharedStrings.xml", remaining_budget=budget)
    strings: list[str] = []
    for si in root:
        if si.tag.endswith("si"):
            strings.append(_xml_text(si))
    return strings


def _first_sheet_path(archive: zipfile.ZipFile) -> str:
    names = set(archive.namelist())
    if "xl/worksheets/sheet1.xml" in names:
        return "xl/worksheets/sheet1.xml"
    for name in sorted(names):
        if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
            return name
    raise ValueError("Aucune feuille Excel trouvee dans le classeur.")


def read_xlsx_rows(content: bytes, *, max_rows: int = 2000) -> list[dict[str, str]]:
    """Read the first sheet of an .xlsx file into dict rows keyed by header names."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ValueError("Fichier Excel (.xlsx) invalide.") from exc

    budget = [XLSX_MAX_TOTAL_UNCOMPRESSED_BYTES]
    with archive:
        shared = _parse_shared_strings(archive, budget=budget)
        sheet_path = _first_sheet_path(archive)
        root = safe_zip_parse_xml(archive, sheet_path, remaining_budget=budget)

    raw_rows: list[list[str]] = []
    for row_el in root.iter():
        if not row_el.tag.endswith("}row") and row_el.tag != "row":
            continue
        row_map: dict[int, str] = {}
        max_col = -1
        for cell in row_el:
            if not (cell.tag.endswith("}c") or cell.tag == "c"):
                continue
            ref = cell.attrib.get("r", "")
            if ref:
                idx = safe_col_index(ref, max_cols=XLSX_MAX_COLS)
                if idx is None:
                    continue
            else:
                idx = max_col + 1
                if idx >= XLSX_MAX_COLS:
                    continue
            max_col = max(max_col, idx)
            cell_type = cell.attrib.get("t", "")

            val = ""
            if cell_type == "inlineStr":
                for child in cell:
                    if child.tag.endswith("}is") or child.tag == "is":
                        val = _xml_text(child)
                        break
            else:
                v_el = next((c for c in cell if c.tag.endswith("}v") or c.tag == "v"), None)
                raw_val = v_el.text if v_el is not None and v_el.text is not None else ""
                if cell_type == "s" and raw_val.isdigit():
                    s_idx = int(raw_val)
                    val = shared[s_idx] if 0 <= s_idx < len(shared) else ""
                else:
                    val = raw_val
            row_map[idx] = val.strip()

        if max_col >= 0:
            row_vals = [row_map.get(i, "") for i in range(max_col + 1)]
            if any(cell for cell in row_vals):
                raw_rows.append(row_vals)
                if len(raw_rows) > max_rows + 1:
                    raise ValueError(f"Au plus {max_rows} eleves par fichier.")

    if not raw_rows:
        return []

    headers = [header.strip() for header in raw_rows[0]]
    records: list[dict[str, str]] = []
    for values in raw_rows[1:]:
        record: dict[str, str] = {}
        for idx, header in enumerate(headers):
            if not header:
                continue
            record[header] = values[idx] if idx < len(values) else ""
        if any(record.values()):
            records.append(record)
    return records


def parse_flexible_date(raw: str | None) -> date | None:
    """Parse ISO, DD/MM/YYYY, DD-MM-YYYY, or Excel serial date strings."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return None

    # Excel serial date (e.g. "39512" or "39512.0")
    if re.fullmatch(r"\d{4,5}(?:\.0+)?", cleaned):
        serial = int(float(cleaned))
        if 1 <= serial <= 80000:
            return _EXCEL_EPOCH + timedelta(days=serial)

    # ISO timestamp or date
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(cleaned[:10], fmt).date()
        except ValueError:
            continue
    return None


def build_student_import_template_xlsx(rows: list[tuple[str, ...]]) -> bytes:
    """Generate an .xlsx import template matching the CSV columns."""
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True, "strings_to_formulas": False})
    sheet = workbook.add_worksheet("Eleves")
    header_fmt = workbook.add_format(
        {
            "bold": True,
            "bg_color": "#0F3D5E",
            "font_color": "#FFFFFF",
            "border": 1,
            "align": "center",
            "valign": "vcenter",
        }
    )
    cell_fmt = workbook.add_format({"border": 1, "valign": "vcenter", "num_format": "@"})

    for row_idx, row in enumerate(rows):
        fmt = header_fmt if row_idx == 0 else cell_fmt
        for col_idx, val in enumerate(row):
            sheet.write_string(row_idx, col_idx, csv_safe_cell(val), fmt)

    default_widths = [22, 18, 18, 14, 16, 20]
    col_count = len(rows[0]) if rows else len(default_widths)
    for col_idx in range(col_count):
        width = default_widths[col_idx] if col_idx < len(default_widths) else 18
        sheet.set_column(col_idx, col_idx, width, cell_fmt)
    sheet.set_row(0, 24)
    workbook.close()
    return output.getvalue()
