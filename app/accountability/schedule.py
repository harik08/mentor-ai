"""
app/accountability/schedule.py — Schedule evaluation DSL for commitments.
Pure Python, zero dependencies outside standard library date/json/logger.
"""
import json
from typing import Optional, Dict, Any, List
from datetime import date, timedelta

from app.utils.logger import get_logger

logger = get_logger(__name__)


def recurring_schedule(cron_expression: str):
    """Convert common human reminder schedules to the tracker's existing DSL."""
    try:
        minute, hour, day, month, weekday = cron_expression.split()
        if not minute.isdecimal() or not hour.isdecimal() or not 0 <= int(minute) < 60 or not 0 <= int(hour) < 24 or month != '*':
            raise ValueError()
        clock = f'{int(hour):02d}:{int(minute):02d}'
        if weekday == '*' and day == '*':
            return {'freq': 'daily'}, clock
        if weekday == '*' and day.isdecimal() and 1 <= int(day) <= 31:
            return {'freq': 'monthly', 'day_of_month': int(day)}, clock
        if day != '*':
            raise ValueError()
        days = set()
        for part in weekday.split(','):
            if '-' in part:
                begin, end = map(int, part.split('-'))
                if not 0 <= begin <= end <= 7:
                    raise ValueError()
                days.update(range(begin, end + 1))
            else:
                days.add(int(part))
        if not days or any(not 0 <= value <= 7 for value in days):
            raise ValueError()
        mapped = sorted({(value + 6) % 7 for value in days})
        return {'freq': 'weekly', 'days': mapped}, clock
    except (ValueError, TypeError, AttributeError):
        raise ValueError('Use a daily, weekday, weekly, or monthly reminder at one specific time.') from None


def fires_on(schedule_json: str, day: date, start_date: date, end_date: Optional[date] = None) -> bool:
    """
    Evaluates whether a commitment's schedule fires on a given date.
    
    Supported DSL freq values:
      - 'once': Fires only on start_date
      - 'daily': Fires every day
      - 'weekdays': Fires Mon-Fri (day.weekday() 0..4)
      - 'weekly': Fires on specified days list [0..6] (0=Monday)
      - 'monthly': Fires on day_of_month (1..31)
      - 'n_per_week': Returns False (materialized on demand)
    """
    # Boundary checks
    if day < start_date:
        return False
    if end_date is not None and day > end_date:
        return False
    
    try:
        schedule = json.loads(schedule_json) if isinstance(schedule_json, str) else schedule_json
    except Exception as e:
        logger.warning(f"Invalid schedule_json: {schedule_json}, error: {e}")
        return False
    
    if not isinstance(schedule, dict):
        logger.warning(f"schedule_json did not parse to dict: {schedule_json}")
        return False
    
    freq = schedule.get("freq")
    
    if freq == "once":
        return day == start_date
    
    elif freq == "daily":
        return True
    
    elif freq == "weekdays":
        return day.weekday() in (0, 1, 2, 3, 4)
    
    elif freq == "weekly":
        days = schedule.get("days", [])
        return day.weekday() in days
    
    elif freq == "monthly":
        dom = schedule.get("day_of_month")
        return day.day == dom
    
    elif freq == "n_per_week":
        # Instances are recorded on demand
        return False
    
    else:
        logger.warning(f"Unknown schedule frequency: {freq} in {schedule_json}")
        return False


def next_occurrence(
    schedule_json: str,
    after: date,
    start_date: date,
    end_date: Optional[date] = None,
    max_days: int = 365
) -> Optional[date]:
    """
    Finds the next upcoming date after `after` when the schedule will fire, up to `max_days`.
    Returns None if no occurrence is found within range or before end_date.
    """
    current = after + timedelta(days=1)
    for _ in range(max_days):
        if end_date and current > end_date:
            return None
        if fires_on(schedule_json, current, start_date, end_date):
            return current
        current += timedelta(days=1)
    return None
