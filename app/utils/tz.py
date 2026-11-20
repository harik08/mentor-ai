"""
app/utils/tz.py — All server-side date/time logic runs in Asia/Kolkata (IST, UTC+05:30).
Nothing in this codebase may call datetime.now() directly; use these helpers.
"""
from datetime import datetime, date, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def now_ist() -> datetime:
    """Current wall-clock time in IST (timezone-aware)."""
    return datetime.now(IST)


def now_ist_naive() -> datetime:
    """Current IST time as a naive datetime, for comparison with naive DB timestamps."""
    return datetime.now(IST).replace(tzinfo=None)


def today_ist() -> date:
    """Current calendar date in IST."""
    return now_ist().date()


def now_iso() -> str:
    """Current IST timestamp, ISO-8601 with offset."""
    return now_ist().isoformat()


def to_ist(dt: datetime) -> datetime:
    """Converts any datetime to IST. Naive inputs are assumed to already be IST."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def parse_timestamp(value, naive_timezone=IST) -> datetime:
    """Normalize stored times; SQLite chat timestamps are UTC, task wall times are IST."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if not isinstance(dt, datetime):
        raise ValueError("Expected an ISO timestamp")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=naive_timezone)
    return dt.astimezone(IST)
