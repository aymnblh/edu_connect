"""Shared safety helpers for spreadsheet/CSV exports (CWE-1236) and XLSX XML parsing."""
from __future__ import annotations

import re
import zipfile
from xml.etree import ElementTree as StdlibET

try:
    from defusedxml import ElementTree as SafeET
except ImportError:  # pragma: no cover - fallback when defusedxml is absent
    SafeET = StdlibET

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_CELL_REF_RE = re.compile(r"^([A-Z]{1,4})")

XLSX_MAX_COLS = 200
XLSX_MAX_SHEETS = 200
XLSX_MAX_MEMBER_BYTES = 10 * 1024 * 1024
XLSX_MAX_TOTAL_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
_READ_CHUNK_SIZE = 64 * 1024


def csv_safe_cell(value: object) -> str:
    """Neutralize spreadsheet formula triggers (CWE-1236) in exported CSV/Excel text cells."""
    text = "" if value is None else str(value)
    stripped = text.lstrip(" ")
    if stripped and stripped[0] in _FORMULA_PREFIXES:
        return f"'{text}"
    return text


def safe_col_index(cell_ref: str, *, max_cols: int = XLSX_MAX_COLS) -> int | None:
    """Convert an Excel cell reference (e.g. 'AB12') to a 0-based column index.

    Returns None when the reference is invalid or exceeds ``max_cols`` to prevent
    unbounded list allocation from crafted references like ``ZZZZZZ1``.
    """
    match = _CELL_REF_RE.match((cell_ref or "").upper())
    if not match:
        return None
    col = 0
    for ch in match.group(1):
        col = col * 26 + (ord(ch) - ord("A") + 1)
    idx = col - 1
    if idx < 0 or idx >= max_cols:
        return None
    return idx


def safe_zip_parse_xml(
    archive: zipfile.ZipFile,
    member_name: str,
    *,
    remaining_budget: list[int],
    max_member_bytes: int = XLSX_MAX_MEMBER_BYTES,
) -> StdlibET.Element:
    """Decompress and parse a single XML member from an XLSX archive safely.

    Enforces per-member and cumulative uncompressed byte limits (defending against
    zip bombs), rejects DTD/entity declarations, and parses with ``defusedxml``.
    """
    chunks: list[bytes] = []
    member_total = 0
    with archive.open(member_name, "r") as stream:
        while True:
            chunk = stream.read(_READ_CHUNK_SIZE)
            if not chunk:
                break
            member_total += len(chunk)
            remaining_budget[0] -= len(chunk)
            if member_total > max_member_bytes or remaining_budget[0] < 0:
                raise ValueError("Fichier Excel (.xlsx) trop volumineux apres decompression.")
            chunks.append(chunk)

    raw = b"".join(chunks)
    if b"<!DOCTYPE" in raw[:4096].upper() or b"<!ENTITY" in raw[:4096].upper():
        raise ValueError("Fichier Excel (.xlsx) invalide (declaration XML interdite).")

    try:
        return SafeET.fromstring(raw)
    except Exception as exc:
        raise ValueError("Contenu XML Excel (.xlsx) invalide.") from exc
