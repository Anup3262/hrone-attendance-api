"""Attendance calculations for IST shifts. All input instants must be timezone-aware."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

IST = timezone(timedelta(hours=5, minutes=30))
UTC = timezone.utc


def trunc_sec(dt: datetime) -> datetime:
    """R1: instants are truncated to whole seconds before they are stored or
    used in any calculation."""
    return dt.replace(microsecond=0)


def dt_to_ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def ms_to_dt(ms: int) -> datetime:
    """Epoch millis -> aware UTC datetime, truncated to whole seconds (R1)."""
    return trunc_sec(datetime.fromtimestamp(ms / 1000, tz=UTC))


def round_half_up(value: float, places: int) -> float:
    """R8: half-up rounding (Decimal), never Python's banker's round()."""
    quantum = Decimal(1).scaleb(-places)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def parse_shift(t: str) -> tuple:
    h, m = t.split(":")
    return int(h), int(m)


def is_overnight(shift_start: str, shift_end: str) -> bool:
    return shift_end <= shift_start


def attendance_date(punch_in_utc: datetime, shift_start: str, shift_end: str) -> str:
    """R1: the IST calendar date of the punch-in. Exception for overnight
    shifts (shift_end <= shift_start): a punch-in whose IST time is earlier
    than shift_end belongs to the shift that started the previous day."""
    ist = punch_in_utc.astimezone(IST)
    if is_overnight(shift_start, shift_end):
        eh, em = parse_shift(shift_end)
        if (ist.hour, ist.minute, ist.second) < (eh, em, 0):
            ist -= timedelta(days=1)
    return ist.date().isoformat()


def compute_late_minutes(punch_in_utc: datetime, shift_start: str, att_date: str) -> int:
    """R2: grace period is 10 minutes. Late only when the punch-in is strictly
    more than 10:00 after shift_start; then whole minutes (floor) elapsed
    since shift_start. Otherwise 0."""
    ist = punch_in_utc.astimezone(IST)
    h, m = parse_shift(shift_start)
    start = datetime.fromisoformat(att_date).replace(hour=h, minute=m, tzinfo=IST)
    delta = (ist - start).total_seconds()
    if delta > 10 * 60:
        return int(delta // 60)
    return 0


def shift_end_dt(att_date: str, shift_start: str, shift_end: str) -> datetime:
    """Shift end as an IST datetime. For overnight shifts it falls on the next
    calendar day (R1)."""
    y, mo, d = (int(x) for x in att_date.split("-"))
    h, mi = parse_shift(shift_end)
    dt = datetime(y, mo, d, h, mi, tzinfo=IST)
    if is_overnight(shift_start, shift_end):
        dt += timedelta(days=1)
    return dt


def compute_overtime_minutes(punch_out_utc: datetime, att_date: str,
                             shift_start: str, shift_end: str) -> int:
    """R3: whole minutes (floor) between shift_end and punch_out, counted only
    when that is >= 30; otherwise 0."""
    mins = int((punch_out_utc - shift_end_dt(att_date, shift_start, shift_end)
                ).total_seconds() // 60)
    return mins if mins >= 30 else 0


def compute_work_hours(punch_in_utc: datetime, punch_out_utc: datetime) -> float:
    """R4: (punch_out - punch_in) in hours, rounded half-up to 2 decimals.
    Computed from integer millis so the Decimal arithmetic is exact."""
    ms = dt_to_ms(punch_out_utc) - dt_to_ms(punch_in_utc)
    return float((Decimal(ms) / Decimal(3600000)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP))


def derived_fields(status: str, punch_in_utc, punch_out_utc,
                   att_date: str, shift_start: str, shift_end: str) -> dict:
    """Recompute the four stored derived values from the final times (R2-R5).
    Used by punch-in, punch-out and every regularization."""
    if status in ("ABSENT", "LEAVE"):
        return {"work_hours": None, "late_minutes": 0,
                "overtime_minutes": 0, "half_day": False}
    late = compute_late_minutes(punch_in_utc, shift_start, att_date)
    if punch_out_utc is None:
        return {"work_hours": None, "late_minutes": late,
                "overtime_minutes": 0, "half_day": False}
    wh = compute_work_hours(punch_in_utc, punch_out_utc)
    return {
        "work_hours": wh,
        "late_minutes": late,
        "overtime_minutes": compute_overtime_minutes(
            punch_out_utc, att_date, shift_start, shift_end),
        "half_day": wh < 4.50,  # R5: on the rounded work_hours
    }
