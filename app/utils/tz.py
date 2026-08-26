"""
app/utils/tz.py — Timezone and date helpers (defaults to local time/system clock or IST).
"""
from datetime import datetime, date, timezone, timedelta

# IST is UTC+5:30
IST_OFFSET = timezone(timedelta(hours=5, minutes=30))


def now_ist() -> datetime:
    """Return current datetime."""
    return datetime.now()


def today_ist() -> date:
    """Return current date."""
    return date.today()


def now_iso() -> str:
    """Return current ISO formatted timestamp string."""
    return datetime.now().isoformat()
