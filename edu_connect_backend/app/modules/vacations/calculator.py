"""Pure arithmetic & calendar helpers for teacher vacation hours and DA payouts."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
import re
from typing import Iterable

from app.modules.finance.fees import CENT, dec, money
from app.modules.schools.calendar import ALGERIA_TZ

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def current_algeria_month(now: datetime | None = None) -> str:
    ref = now.astimezone(ALGERIA_TZ) if now else datetime.now(ALGERIA_TZ)
    return ref.strftime("%Y-%m")


def current_algeria_date(now: datetime | None = None) -> date:
    ref = now.astimezone(ALGERIA_TZ) if now else datetime.now(ALGERIA_TZ)
    return ref.date()


def parse_time_minutes(value: str) -> int:
    match = _TIME_RE.match((value or "").strip())
    if not match:
        raise ValueError("Format d'heure invalide (attendu HH:MM).")
    return int(match.group(1)) * 60 + int(match.group(2))


def duration_minutes_between(start_time: str, end_time: str) -> int:
    start_m = parse_time_minutes(start_time)
    end_m = parse_time_minutes(end_time)
    if end_m <= start_m:
        raise ValueError("L'heure de fin doit etre posterieure a l'heure de debut.")
    return end_m - start_m


def month_bounds(month: str) -> tuple[date, date]:
    match = _MONTH_RE.match((month or "").strip())
    if not match:
        raise ValueError("Format de mois invalide (attendu YYYY-MM).")
    year = int(match.group(1))
    mon = int(match.group(2))
    start = date(year, mon, 1)
    if mon == 12:
        end_exclusive = date(year + 1, 1, 1)
    else:
        end_exclusive = date(year, mon + 1, 1)
    return start, end_exclusive


def iter_dates_between(start: date, end_exclusive: date) -> list[date]:
    days: list[date] = []
    cur = start
    while cur < end_exclusive:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def rate_for_session_type(profile, session_type: str) -> Decimal:
    """Resolve the hourly rate (DA/h) for a session type (CM/TD/TP/exam/makeup)."""
    if profile is None:
        return Decimal("0.00")
    st = (session_type or "CM").upper()
    if st == "CM" and getattr(profile, "cm_rate_dzd", None) is not None:
        return dec(profile.cm_rate_dzd)
    if st == "TD" and getattr(profile, "td_rate_dzd", None) is not None:
        return dec(profile.td_rate_dzd)
    if st == "TP" and getattr(profile, "tp_rate_dzd", None) is not None:
        return dec(profile.tp_rate_dzd)
    return dec(getattr(profile, "hourly_rate_dzd", 0))


def compute_session_amount(duration_minutes: int, hourly_rate_dzd: Decimal | float | int) -> Decimal:
    """Exact DA amount = (duration_minutes / 60) * hourly_rate_dzd rounded HALF_UP to 0.01."""
    if duration_minutes <= 0:
        return Decimal("0.00")
    rate = dec(hourly_rate_dzd)
    if rate <= 0:
        return Decimal("0.00")
    return (Decimal(duration_minutes) * rate / Decimal(60)).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_net_with_tax(gross_amount_dzd: Decimal | float | int, tax_rate_percent: Decimal | float | int) -> tuple[Decimal, Decimal]:
    """Compute (irg_tax_amount_dzd, net_amount_dzd) with exact Decimal precision."""
    gross = dec(gross_amount_dzd)
    pct = max(min(dec(tax_rate_percent), Decimal("100")), Decimal("0"))
    tax = (gross * pct / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
    net = max(gross - tax, Decimal("0.00"))
    return tax, net


def minutes_to_hours(minutes: int) -> float:
    return round((minutes or 0) / 60.0, 2)


def summarize_teacher_sessions(sessions: Iterable, *, tax_rate_percent: Decimal | float | int = 0) -> dict:
    """Aggregate pointed, validated and rejected sessions into a monthly summary dict."""
    total_sessions = 0
    validated_sessions = 0
    pending_sessions = 0
    rejected_sessions = 0
    attendance_verified_sessions = 0
    validated_minutes = 0
    pending_minutes = 0
    validated_gross = Decimal("0.00")
    pending_gross = Decimal("0.00")

    for s in sessions:
        total_sessions += 1
        if getattr(s, "attendance_linked", False):
            attendance_verified_sessions += 1
        status = getattr(s, "status", "pointed")
        mins = int(getattr(s, "duration_minutes", 0) or 0)
        amt = dec(getattr(s, "amount_dzd", 0))
        if status == "validated":
            validated_sessions += 1
            validated_minutes += mins
            validated_gross += amt
        elif status == "pointed":
            pending_sessions += 1
            pending_minutes += mins
            pending_gross += amt
        elif status == "rejected":
            rejected_sessions += 1

    tax_dec, net_dec = compute_net_with_tax(validated_gross, tax_rate_percent)
    est_tax_dec, est_net_dec = compute_net_with_tax(validated_gross + pending_gross, tax_rate_percent)
    return {
        "total_sessions": total_sessions,
        "validated_sessions": validated_sessions,
        "pending_sessions": pending_sessions,
        "rejected_sessions": rejected_sessions,
        "attendance_verified_sessions": attendance_verified_sessions,
        "validated_minutes": validated_minutes,
        "pending_minutes": pending_minutes,
        "validated_hours": minutes_to_hours(validated_minutes),
        "pending_hours": minutes_to_hours(pending_minutes),
        "total_hours": minutes_to_hours(validated_minutes + pending_minutes),
        "gross_amount_dzd": money(validated_gross),
        "pending_amount_dzd": money(pending_gross),
        "tax_rate_percent": money(tax_rate_percent),
        "tax_amount_dzd": money(tax_dec),
        "net_amount_dzd": money(net_dec),
        "estimated_net_dzd": money(est_net_dec),
        "estimated_tax_dzd": money(est_tax_dec),
    }
