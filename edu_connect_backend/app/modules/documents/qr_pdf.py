"""Zero-dependency pure-Python ISO/IEC 18004 QR encoder and PDF 1.4 renderer.

Produces genuine, print-ready A4 PDF files with embedded crisp vector QR codes
for official attestations (inscription, scolarite, recu de paiement) and
monthly teacher vacation statements, with zero external binary dependencies.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re
from typing import Iterable


# ── Pure-Python ISO/IEC 18004 QR Code (Byte mode, ECC Level M, Versions 1-9) ─

# (size, data_codewords, ec_per_block, g1_blocks, g1_data, g2_blocks, g2_data, alignment_centers)
_QR_VERSIONS_M: dict[int, tuple[int, int, int, int, int, int, int, tuple[int, ...]]] = {
    1: (21, 16, 10, 1, 16, 0, 0, ()),
    2: (25, 28, 16, 1, 28, 0, 0, (6, 18)),
    3: (29, 44, 26, 1, 44, 0, 0, (6, 22)),
    4: (33, 64, 18, 2, 32, 0, 0, (6, 26)),
    5: (37, 86, 24, 2, 43, 0, 0, (6, 30)),
    6: (41, 108, 16, 4, 27, 0, 0, (6, 34)),
    7: (45, 124, 18, 4, 31, 0, 0, (6, 22, 38)),
    8: (49, 154, 22, 2, 38, 2, 39, (6, 24, 42)),
    9: (53, 182, 22, 3, 36, 2, 37, (6, 26, 46)),
}

# GF(256) tables with primitive polynomial 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_val = 1
for _i in range(255):
    _GF_EXP[_i] = _val
    _GF_LOG[_val] = _i
    _val <<= 1
    if _val & 0x100:
        _val ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        next_poly = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, factor)
        poly = next_poly
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data):]


def _bch_format_bits_m(mask_id: int) -> int:
    # ECC Level M = 00 in ISO/IEC 18004
    data = (0b00 << 3) | (mask_id & 0b111)
    rem = data << 10
    for bit in range(14, 9, -1):
        if rem & (1 << bit):
            rem ^= 0b10100110111 << (bit - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def _bch_version_bits(version: int) -> int:
    rem = version << 12
    for bit in range(17, 11, -1):
        if rem & (1 << bit):
            rem ^= 0b1111100100101 << (bit - 12)
    return (version << 12) | rem


def _mask_condition(mask_id: int, r: int, c: int) -> bool:
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _qr_penalty(matrix: list[list[bool]]) -> int:
    n = len(matrix)
    penalty = 0
    # Rule 1: adjacent modules in row/column
    for line in matrix:
        run = 1
        for i in range(1, n):
            if line[i] == line[i - 1]:
                run += 1
            else:
                if run >= 5:
                    penalty += 3 + (run - 5)
                run = 1
        if run >= 5:
            penalty += 3 + (run - 5)
    for c in range(n):
        run = 1
        for r in range(1, n):
            if matrix[r][c] == matrix[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    penalty += 3 + (run - 5)
                run = 1
        if run >= 5:
            penalty += 3 + (run - 5)
    # Rule 2: 2x2 blocks
    for r in range(n - 1):
        for c in range(n - 1):
            v = matrix[r][c]
            if v == matrix[r][c + 1] == matrix[r + 1][c] == matrix[r + 1][c + 1]:
                penalty += 3
    # Rule 4: balance of dark modules
    dark = sum(1 for row in matrix for cell in row if cell)
    ratio = abs((dark * 100 // (n * n)) - 50)
    penalty += (ratio // 5) * 10
    return penalty


def generate_qr_matrix(payload: str) -> list[list[bool]]:
    """Encode ``payload`` as an ISO/IEC 18004 QR Code (ECC Level M) boolean matrix."""
    raw = payload.encode("utf-8")
    # Byte mode overhead: 4 mode bits + 8 count bits = 12 bits (+ up to 4 terminator bits)
    needed_codewords = (12 + len(raw) * 8 + 7) // 8
    chosen_version = None
    for ver, spec in _QR_VERSIONS_M.items():
        if spec[1] >= needed_codewords:
            chosen_version = ver
            break
    if chosen_version is None:
        raw = raw[:180]
        chosen_version = 9

    size, total_data, ec_per_block, g1_blocks, g1_data, g2_blocks, g2_data, align_coords = _QR_VERSIONS_M[chosen_version]

    # Build bit stream: Byte mode (0100) + 8-bit length + bytes + terminator + pad bytes
    bits: list[int] = [0, 1, 0, 0]
    length = len(raw)
    for shift in range(7, -1, -1):
        bits.append((length >> shift) & 1)
    for byte in raw:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    cap_bits = total_data * 8
    term_len = min(4, cap_bits - len(bits))
    bits.extend([0] * term_len)
    while len(bits) % 8 != 0:
        bits.append(0)
    data_bytes = [
        int("".join(str(b) for b in bits[i : i + 8]), 2)
        for i in range(0, len(bits), 8)
    ]
    pad_toggle = 0
    while len(data_bytes) < total_data:
        data_bytes.append(0xEC if pad_toggle == 0 else 0x11)
        pad_toggle ^= 1

    # Split into blocks and compute Reed-Solomon EC codewords
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    offset = 0
    for _ in range(g1_blocks):
        blk = data_bytes[offset : offset + g1_data]
        offset += g1_data
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_per_block))
    for _ in range(g2_blocks):
        blk = data_bytes[offset : offset + g2_data]
        offset += g2_data
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_per_block))

    # Interleave data codewords, then EC codewords
    interleaved: list[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                interleaved.append(blk[i])
    for i in range(ec_per_block):
        for blk in ec_blocks:
            interleaved.append(blk[i])

    all_bits: list[bool] = []
    for byte in interleaved:
        for shift in range(7, -1, -1):
            all_bits.append(bool((byte >> shift) & 1))

    # Build base matrix and function-module reservation mask
    base: list[list[bool]] = [[False] * size for _ in range(size)]
    reserved: list[list[bool]] = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            base[r][c] = val
            reserved[r][c] = True

    def place_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if dr in (-1, 7) or dc in (-1, 7):
                    set_func(r, c, False)
                elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                    set_func(r, c, True)
                else:
                    set_func(r, c, False)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        set_func(6, i, i % 2 == 0)
        set_func(i, 6, i % 2 == 0)

    # Alignment patterns
    for ar in align_coords:
        for ac in align_coords:
            if reserved[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    is_dark = max(abs(dr), abs(dc)) != 1
                    set_func(ar + dr, ac + dc, is_dark)

    # Reserve format info regions & dark module
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(size - 8, size):
        reserved[8][i] = True
        reserved[i][8] = True
    set_func(4 * chosen_version + 9, 8, True)

    # Version information blocks for Version >= 7
    if chosen_version >= 7:
        vbits = _bch_version_bits(chosen_version)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            r = i // 3
            c = size - 11 + (i % 3)
            set_func(r, c, bit)
            set_func(c, r, bit)

    # Zig-zag data placement
    bit_idx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[row][c]:
                    base[row][c] = all_bits[bit_idx] if bit_idx < len(all_bits) else False
                    bit_idx += 1
        upward = not upward
        col -= 2

    def apply_mask(mask_id: int) -> list[list[bool]]:
        grid = [row[:] for row in base]
        for r in range(size):
            for c in range(size):
                if not reserved[r][c] and _mask_condition(mask_id, r, c):
                    grid[r][c] = not grid[r][c]
        # Write 15-bit format info (MSB = bit 14)
        fmt = _bch_format_bits_m(mask_id)
        f_bits = [bool((fmt >> i) & 1) for i in range(14, -1, -1)]
        # Top-left around finder
        top_left_coords = [
            (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
            (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
        ]
        for idx, (r, c) in enumerate(top_left_coords):
            grid[r][c] = f_bits[idx]
        # Bottom-left & top-right
        for idx in range(7):
            grid[size - 1 - idx][8] = f_bits[idx]
        for idx in range(8):
            grid[8][size - 8 + idx] = f_bits[7 + idx]
        return grid

    best_grid = None
    best_score = 10**9
    for mask_id in range(8):
        candidate = apply_mask(mask_id)
        score = _qr_penalty(candidate)
        if score < best_score:
            best_score = score
            best_grid = candidate
    assert best_grid is not None
    return best_grid


# ── Pure-Python PDF 1.4 Document Builder ─────────────────────────────────────

_CHAR_REPLACEMENTS = {
    "\u2019": "'",
    "\u2018": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u00a0": " ",
    "\u202f": " ",
    "\u2026": "...",
}


def _pdf_encode_winansi(text: str) -> bytes:
    """Encode text safely for PDF Type1 WinAnsiEncoding (preserves French accents)."""
    cleaned = text or ""
    for src, dst in _CHAR_REPLACEMENTS.items():
        cleaned = cleaned.replace(src, dst)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    raw = cleaned.encode("cp1252", errors="replace")
    out = bytearray()
    for b in raw:
        if b in (ord("\\"), ord("("), ord(")")):
            out.append(ord("\\"))
            out.append(b)
        elif 32 <= b <= 126:
            out.append(b)
        else:
            out.extend(f"\\{b:03o}".encode("ascii"))
    return bytes(out)


def _wrap_text(text: str, max_chars: int) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= max_chars:
            current = f"{current} {word}"
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _approx_text_width(text: str, font_size: float, bold: bool = False) -> float:
    factor = 0.54 if bold else 0.50
    return len(text) * font_size * factor


class _SimplePdfPage:
    """Builds a single A4 PDF page stream (595.28 x 841.89 pt)."""

    WIDTH = 595.28
    HEIGHT = 841.89

    def __init__(self) -> None:
        self._ops: list[bytes] = []

    def rect(
        self,
        x: float,
        y_top: float,
        w: float,
        h: float,
        *,
        fill_rgb: tuple[float, float, float] | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        line_width: float = 0.8,
    ) -> None:
        y = self.HEIGHT - y_top - h
        parts: list[str] = ["q"]
        if fill_rgb:
            parts.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb:
            parts.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG {line_width:.2f} w")
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        parts.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op} Q")
        self._ops.append(" ".join(parts).encode("ascii"))

    def line(
        self,
        x1: float,
        y1_top: float,
        x2: float,
        y2_top: float,
        *,
        rgb: tuple[float, float, float] = (0.75, 0.78, 0.82),
        line_width: float = 0.8,
    ) -> None:
        y1 = self.HEIGHT - y1_top
        y2 = self.HEIGHT - y2_top
        cmd = f"q {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG {line_width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q"
        self._ops.append(cmd.encode("ascii"))

    def text(
        self,
        x: float,
        y_top: float,
        value: str,
        *,
        size: float = 10.5,
        font: str = "F1",
        rgb: tuple[float, float, float] = (0.09, 0.12, 0.17),
        align: str = "left",
    ) -> None:
        if not value:
            return
        draw_x = x
        bold = font == "F2"
        if align == "center":
            draw_x = x - (_approx_text_width(value, size, bold) / 2.0)
        elif align == "right":
            draw_x = x - _approx_text_width(value, size, bold)
        y = self.HEIGHT - y_top
        encoded = _pdf_encode_winansi(value)
        prefix = f"q {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg BT /{font} {size:.2f} Tf {draw_x:.2f} {y:.2f} Td (".encode("ascii")
        self._ops.append(prefix + encoded + b") Tj ET Q")

    def qr_code(self, payload: str, x: float, y_top: float, size_pt: float = 88.0) -> None:
        matrix = generate_qr_matrix(payload)
        n = len(matrix)
        quiet = 2
        total_modules = n + quiet * 2
        cell = size_pt / total_modules
        # White quiet-zone background + subtle border
        self.rect(x, y_top, size_pt, size_pt, fill_rgb=(1.0, 1.0, 1.0), stroke_rgb=(0.82, 0.85, 0.89), line_width=0.6)
        cmds: list[str] = ["q 0.05 0.07 0.11 rg"]
        for r, row in enumerate(matrix):
            for c, is_dark in enumerate(row):
                if not is_dark:
                    continue
                mx = x + (c + quiet) * cell
                my_top = y_top + (r + quiet) * cell
                my = self.HEIGHT - my_top - cell
                cmds.append(f"{mx:.2f} {my:.2f} {cell + 0.08:.2f} {cell + 0.08:.2f} re")
        cmds.append("f Q")
        self._ops.append("\n".join(cmds).encode("ascii"))

    def build_pdf(self) -> bytes:
        stream = b"\n".join(self._ops)
        objects: list[bytes] = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.WIDTH:.2f} {self.HEIGHT:.2f}] "
                "/Resources << /Font << /F1 4 0 R /F2 5 0 R /F3 6 0 R /F4 7 0 R >> >> "
                "/Contents 8 0 R >>"
            ).encode("ascii"),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>",
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream",
        ]
        chunks: list[bytes] = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
        offsets: list[int] = [0]
        pos = len(chunks[0])
        for idx, obj in enumerate(objects, start=1):
            offsets.append(pos)
            entry = f"{idx} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"
            chunks.append(entry)
            pos += len(entry)
        xref_pos = pos
        xref_lines = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")]
        for offset in offsets[1:]:
            xref_lines.append(f"{offset:010d} 00000 n \n".encode("ascii"))
        chunks.extend(xref_lines)
        chunks.append(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        return b"".join(chunks)


def _fmt_da(value: float | Decimal | int | None) -> str:
    if value is None:
        return "0 DA"
    dec_val = Decimal(str(value)).quantize(Decimal("0.01"))
    formatted = f"{dec_val:,.2f}".replace(",", " ").replace(".", ",")
    if formatted.endswith(",00"):
        formatted = formatted[:-3]
    return f"{formatted} DA"


def _fmt_fr_date(value: str | datetime | None) -> str:
    if not value:
        return "-"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y")
    text = str(value)
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.strftime("%d/%m/%Y")
    except ValueError:
        return text[:10]


_DOC_TITLES = {
    "attestation_inscription": "ATTESTATION D'INSCRIPTION",
    "attestation_scolarite": "ATTESTATION DE SCOLARITE",
    "recu_paiement": "RECU DE PAIEMENT OFFICIEL",
}

_PAYMENT_METHOD_LABELS = {
    "cash": "Especes",
    "bank_transfer": "Virement bancaire",
    "ccp": "CCP / BaridiMob",
    "cheque": "Cheque",
}


def render_official_document_pdf(snapshot: dict, *, verify_url: str) -> bytes:
    """Render an official A4 PDF with embedded vector QR code from a document snapshot."""
    page = _SimplePdfPage()
    navy = (0.06, 0.16, 0.30)
    teal = (0.05, 0.45, 0.48)
    slate = (0.35, 0.41, 0.49)
    ink = (0.09, 0.12, 0.17)
    soft_bg = (0.95, 0.97, 0.99)
    border = (0.80, 0.85, 0.90)

    # Outer formal frame
    page.rect(28, 28, 539.28, 785.89, stroke_rgb=navy, line_width=1.4)
    page.rect(32, 32, 531.28, 777.89, stroke_rgb=(0.76, 0.82, 0.88), line_width=0.5)

    # Top accent band
    page.rect(32, 32, 531.28, 10, fill_rgb=navy)

    # Official Republic header
    page.text(
        297.64,
        62,
        "REPUBLIQUE ALGERIENNE DEMOCRATIQUE ET POPULAIRE",
        size=10.5,
        font="F2",
        rgb=navy,
        align="center",
    )
    subtitle = snapshot.get("school_subtitle") or "Etablissement d'Enseignement Prive"
    page.text(297.64, 78, subtitle, size=9.5, font="F3", rgb=slate, align="center")

    school_name = snapshot.get("school_name") or "Etablissement"
    page.text(297.64, 102, school_name.upper(), size=15.5, font="F2", rgb=ink, align="center")

    contact_parts = [p for p in [snapshot.get("school_address"), snapshot.get("school_phone"), snapshot.get("registration_number")] if p]
    if contact_parts:
        page.text(297.64, 118, "  |  ".join(contact_parts), size=8.5, font="F1", rgb=slate, align="center")

    page.line(56, 130, 539, 130, rgb=teal, line_width=1.2)

    # Document reference & date row
    ref_num = snapshot.get("reference_number") or "-"
    issued_date = _fmt_fr_date(snapshot.get("issued_at"))
    academic_year = snapshot.get("academic_year") or "-"
    page.text(56, 150, f"Ref. : {ref_num}", size=9.5, font="F4", rgb=navy)
    page.text(539, 150, f"Annee : {academic_year}", size=9.5, font="F2", rgb=slate, align="right")

    # Document title banner
    doc_type = snapshot.get("document_type") or "attestation_scolarite"
    title = _DOC_TITLES.get(doc_type, "DOCUMENT OFFICIEL")
    page.rect(56, 166, 483, 40, fill_rgb=soft_bg, stroke_rgb=teal, line_width=1.0)
    page.text(297.64, 191, title, size=15, font="F2", rgb=navy, align="center")

    student_name = snapshot.get("student_name") or "-"
    student_number = snapshot.get("student_number") or "-"
    class_name = snapshot.get("class_name") or "-"
    purpose = snapshot.get("purpose")
    city = snapshot.get("school_city") or "Alger"
    director_title = snapshot.get("director_title") or "La Direction"
    director_name = snapshot.get("director_name") or ""

    y = 232.0
    if doc_type == "recu_paiement":
        intro = (
            f"La Direction de {school_name} atteste avoir recu le reglement ci-dessous au titre "
            f"des frais de scolarite pour l'annee {academic_year}."
        )
    elif doc_type == "attestation_inscription":
        intro = (
            f"Le Directeur de {school_name} soussigne certifie que l'etudiant(e) designe(e) ci-dessous "
            f"est regulierement inscrit(e) au sein de notre etablissement pour l'annee {academic_year}."
        )
    else:
        intro = (
            f"Le Directeur de {school_name} soussigne certifie que l'etudiant(e) designe(e) ci-dessous "
            f"poursuit regulierement sa scolarite au sein de notre etablissement pour l'annee {academic_year}."
        )

    for line in _wrap_text(intro, 78):
        page.text(56, y, line, size=11, font="F1", rgb=ink)
        y += 17

    y += 12
    # Structured details box
    rows: list[tuple[str, str]] = [
        ("Nom et Prenom :", student_name),
        ("Matricule / Code :", student_number),
        ("Classe / Filiere :", class_name),
        ("Annee academique :", academic_year),
    ]
    if doc_type == "attestation_inscription" and snapshot.get("enrolled_at"):
        rows.append(("Date d'inscription :", _fmt_fr_date(snapshot.get("enrolled_at"))))
    if doc_type == "recu_paiement":
        pay = snapshot.get("payment") or {}
        method_label = _PAYMENT_METHOD_LABELS.get(str(pay.get("payment_method") or ""), str(pay.get("payment_method") or "-"))
        rows.extend(
            [
                ("Intitule des frais :", str(pay.get("invoice_label") or "-")),
                ("N° de recu caisse :", str(pay.get("receipt_number") or "-")),
                ("Date de paiement :", _fmt_fr_date(pay.get("paid_at"))),
                ("Mode de reglement :", method_label),
                ("Montant recu :", _fmt_da(pay.get("amount"))),
                ("Total des frais :", _fmt_da(pay.get("amount_due"))),
                (
                    "Reste a payer :",
                    "Solde (0 DA)" if float(pay.get("remaining_after") or 0) <= 0 else _fmt_da(pay.get("remaining_after")),
                ),
            ]
        )
    if purpose:
        rows.append(("Motif / Usage :", str(purpose)))

    box_height = 20 + len(rows) * 24
    page.rect(56, y, 483, box_height, fill_rgb=soft_bg, stroke_rgb=border, line_width=0.8)
    row_y = y + 22
    for idx, (label, val) in enumerate(rows):
        if idx > 0:
            page.line(70, row_y - 15, 525, row_y - 15, rgb=(0.88, 0.91, 0.94), line_width=0.4)
        page.text(72, row_y, label, size=10, font="F2", rgb=slate)
        is_highlight = label == "Montant recu :"
        page.text(220, row_y, val[:62], size=11.5 if is_highlight else 10.5, font="F2" if is_highlight else "F1", rgb=teal if is_highlight else ink)
        row_y += 24

    y += box_height + 24

    # Closing legal clause
    closing = (
        "La presente attestation est delivree a l'interesse(e) pour servir et valoir ce que de droit."
        if doc_type != "recu_paiement"
        else "Ce recu officiel fait foi du paiement effectue aupres du secretariat de l'etablissement."
    )
    for line in _wrap_text(closing, 78):
        page.text(56, y, line, size=10.5, font="F3", rgb=slate)
        y += 16

    # Date & signature area
    sig_top = max(y + 24, 575.0)
    page.text(530, sig_top, f"Fait a {city}, le {issued_date}", size=10.5, font="F1", rgb=ink, align="right")
    page.text(530, sig_top + 20, director_title, size=10.5, font="F2", rgb=navy, align="right")
    if director_name:
        page.text(530, sig_top + 35, director_name, size=9.5, font="F1", rgb=slate, align="right")
    page.rect(356, sig_top + 44, 180, 74, stroke_rgb=border, line_width=0.7)
    page.text(446, sig_top + 84, "Cachet et signature", size=8.5, font="F3", rgb=(0.60, 0.65, 0.72), align="center")

    # Verification QR box on bottom left
    qr_top = sig_top + 12
    page.qr_code(verify_url, 56, qr_top, size_pt=92.0)
    page.text(158, qr_top + 18, "AUTHENTICITE VERIFIEE PAR QR", size=9, font="F2", rgb=teal)
    page.text(158, qr_top + 34, "Scannez ce QR code pour verifier ce", size=8.5, font="F1", rgb=slate)
    page.text(158, qr_top + 46, "document en ligne sans compte.", size=8.5, font="F1", rgb=slate)
    verify_code = snapshot.get("verify_code") or ""
    if verify_code:
        page.text(158, qr_top + 64, f"Code : {verify_code}", size=8.5, font="F4", rgb=navy)
    page.text(158, qr_top + 80, verify_url[:44], size=7.5, font="F1", rgb=slate)

    # Footer bar
    page.line(56, 775, 539, 775, rgb=border, line_width=0.6)
    page.text(
        297.64,
        792,
        f"Document genere officiellement via WaselEdu  -  Ref. {ref_num}  -  {issued_date}",
        size=8,
        font="F1",
        rgb=slate,
        align="center",
    )

    return page.build_pdf()


def render_vacation_slip_pdf(
    *,
    school_name: str,
    teacher_name: str,
    teacher_email: str,
    contract_type: str,
    month: str,
    bank_rib: str | None,
    sessions: Iterable[dict],
    total_hours: float,
    gross_amount_dzd: float,
    tax_rate_percent: float,
    tax_amount_dzd: float,
    net_amount_dzd: float,
    closure_status: str | None,
    payment_reference: str | None,
    city: str = "Alger",
) -> bytes:
    """Render an official monthly teacher vacation statement PDF (Etat des vacations)."""
    page = _SimplePdfPage()
    navy = (0.06, 0.16, 0.30)
    teal = (0.05, 0.45, 0.48)
    slate = (0.35, 0.41, 0.49)
    ink = (0.09, 0.12, 0.17)
    soft_bg = (0.95, 0.97, 0.99)
    border = (0.80, 0.85, 0.90)

    page.rect(28, 28, 539.28, 785.89, stroke_rgb=navy, line_width=1.2)
    page.rect(28, 28, 539.28, 10, fill_rgb=navy)

    page.text(297.64, 58, school_name.upper(), size=14, font="F2", rgb=navy, align="center")
    page.text(297.64, 76, f"ETAT INDIVIDUEL DES HEURES DE VACATION  -  MOIS {month}", size=11.5, font="F2", rgb=teal, align="center")
    page.line(44, 88, 551, 88, rgb=border, line_width=0.8)

    # Teacher metadata box
    page.rect(44, 98, 507, 62, fill_rgb=soft_bg, stroke_rgb=border, line_width=0.7)
    page.text(56, 116, f"Enseignant : {teacher_name}", size=10.5, font="F2", rgb=ink)
    page.text(56, 134, f"Email : {teacher_email}", size=9, font="F1", rgb=slate)
    page.text(56, 150, f"Statut : {'Vacataire' if contract_type == 'vacataire' else 'Permanent'}", size=9, font="F1", rgb=slate)

    status_label = {
        "paid": "PAYE",
        "approved": "APPROUVE",
    }.get(closure_status or "", "EN COURS")
    page.text(538, 116, f"Statut : {status_label}", size=10, font="F2", rgb=teal, align="right")
    if bank_rib:
        page.text(538, 134, f"RIB / CCP : {bank_rib}", size=8.5, font="F4", rgb=slate, align="right")
    if payment_reference:
        page.text(538, 150, f"Ref. paiement : {payment_reference}", size=8.5, font="F1", rgb=slate, align="right")

    # Sessions table header
    y = 178.0
    page.rect(44, y, 507, 22, fill_rgb=navy)
    headers = [
        (50, "Date", "left"),
        (108, "Module / Matiere", "left"),
        (235, "Classe", "left"),
        (312, "Type", "left"),
        (350, "Horaire", "left"),
        (422, "Duree", "right"),
        (482, "Tarif/h", "right"),
        (544, "Montant", "right"),
    ]
    for hx, hlabel, halign in headers:
        page.text(hx, y + 14.5, hlabel, size=8.5, font="F2", rgb=(1.0, 1.0, 1.0), align=halign)
    y += 22

    session_list = list(sessions)
    max_rows = 22
    for idx, s in enumerate(session_list[:max_rows]):
        row_bg = (0.98, 0.99, 1.0) if idx % 2 == 1 else (1.0, 1.0, 1.0)
        page.rect(44, y, 507, 19, fill_rgb=row_bg, stroke_rgb=(0.90, 0.92, 0.95), line_width=0.4)
        dur_h = round(int(s.get("duration_minutes") or 0) / 60.0, 2)
        dur_label = f"{dur_h:.2f} h".replace(".", ",")
        page.text(50, y + 13, _fmt_fr_date(s.get("session_date")), size=8.2, font="F1", rgb=ink)
        course_label = str(s.get("course_name") or "-")[:24]
        if s.get("attendance_linked"):
            course_label = f"{course_label} [OK]"
        page.text(108, y + 13, course_label, size=8.2, font="F1", rgb=ink)
        page.text(235, y + 13, str(s.get("class_name") or "-")[:14], size=8.2, font="F1", rgb=slate)
        page.text(312, y + 13, str(s.get("session_type") or "CM")[:6], size=8.2, font="F2", rgb=navy)
        page.text(350, y + 13, f"{s.get('start_time', '')}-{s.get('end_time', '')}", size=8.2, font="F1", rgb=slate)
        page.text(422, y + 13, dur_label, size=8.2, font="F1", rgb=ink, align="right")
        page.text(482, y + 13, _fmt_da(s.get("hourly_rate_dzd")), size=8.2, font="F1", rgb=slate, align="right")
        page.text(544, y + 13, _fmt_da(s.get("amount_dzd")), size=8.2, font="F2", rgb=ink, align="right")
        y += 19

    if len(session_list) > max_rows:
        page.text(50, y + 14, f"... et {len(session_list) - max_rows} autre(s) seance(s) validee(s) incluses dans le total ci-dessous.", size=8.5, font="F3", rgb=slate)
        y += 20

    # Summary totals box
    y = max(y + 16, 610.0)
    page.rect(280, y, 271, 86, fill_rgb=soft_bg, stroke_rgb=teal, line_width=0.9)
    page.text(294, y + 20, "Total heures validees :", size=9.5, font="F1", rgb=slate)
    page.text(538, y + 20, f"{total_hours:.2f} h".replace(".", ","), size=10, font="F2", rgb=ink, align="right")
    page.text(294, y + 38, "Montant Brut :", size=9.5, font="F1", rgb=slate)
    page.text(538, y + 38, _fmt_da(gross_amount_dzd), size=10, font="F2", rgb=ink, align="right")
    page.text(294, y + 56, f"Retenue IRG ({tax_rate_percent:.1f}%) :".replace(".", ","), size=9.5, font="F1", rgb=slate)
    page.text(538, y + 56, f"- {_fmt_da(tax_amount_dzd)}", size=9.5, font="F1", rgb=slate, align="right")
    page.line(292, y + 64, 538, y + 64, rgb=border, line_width=0.7)
    page.text(294, y + 79, "NET A PAYER :", size=10.5, font="F2", rgb=navy)
    page.text(538, y + 79, _fmt_da(net_amount_dzd), size=11.5, font="F2", rgb=teal, align="right")

    # Legend on left of summary
    page.text(44, y + 20, "[OK] = Seance corroboree par l'appel etudiants", size=8.2, font="F3", rgb=slate)
    page.text(44, y + 36, f"Nombre de seances comptabilisees : {len(session_list)}", size=8.5, font="F1", rgb=ink)
    page.text(44, y + 54, f"Fait a {city}, le {datetime.now().strftime('%d/%m/%Y')}", size=8.5, font="F1", rgb=slate)

    # Signature boxes
    sig_y = 720.0
    for sx, label in [(44, "Signature de l'Enseignant"), (218, "Visa Direction Pedagogique"), (392, "Visa Comptabilite / Direction")]:
        page.rect(sx, sig_y, 159, 64, stroke_rgb=border, line_width=0.6)
        page.text(sx + 79.5, sig_y + 15, label, size=8.2, font="F2", rgb=navy, align="center")

    page.text(
        297.64,
        800,
        f"Etat mensuel des vacations genere automatiquement via WaselEdu  -  {school_name}",
        size=7.8,
        font="F1",
        rgb=slate,
        align="center",
    )
    return page.build_pdf()
