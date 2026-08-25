"""
tests/test_schedule.py — Tests for schedule evaluation DSL and occurrence calculations (Phase P3).
"""
import pytest
from datetime import date
from app.accountability.schedule import fires_on, next_occurrence


def test_fires_on_daily():
    """Daily schedule fires on any date between start and end."""
    start = date(2026, 8, 1)
    assert fires_on('{"freq":"daily"}', date(2026, 8, 15), start) is True
    assert fires_on('{"freq":"daily"}', date(2026, 7, 31), start) is False  # before start


def test_fires_on_weekdays():
    """Weekdays schedule fires Mon-Fri (0..4) and not Sat-Sun (5..6)."""
    start = date(2026, 8, 1)
    # 2026-08-24 is Monday (0), 2026-08-28 is Friday (4), 2026-08-29 is Saturday (5)
    assert fires_on('{"freq":"weekdays"}', date(2026, 8, 24), start) is True
    assert fires_on('{"freq":"weekdays"}', date(2026, 8, 28), start) is True
    assert fires_on('{"freq":"weekdays"}', date(2026, 8, 29), start) is False
    assert fires_on('{"freq":"weekdays"}', date(2026, 8, 30), start) is False


def test_fires_on_weekly_mwf():
    """Weekly MWF ([0, 2, 4]) fires only on Monday, Wednesday, Friday."""
    start = date(2026, 8, 1)
    schedule = '{"freq":"weekly","days":[0,2,4]}'
    assert fires_on(schedule, date(2026, 8, 24), start) is True   # Monday
    assert fires_on(schedule, date(2026, 8, 25), start) is False  # Tuesday
    assert fires_on(schedule, date(2026, 8, 26), start) is True   # Wednesday
    assert fires_on(schedule, date(2026, 8, 27), start) is False  # Thursday
    assert fires_on(schedule, date(2026, 8, 28), start) is True   # Friday


def test_fires_on_monthly():
    """Monthly schedule fires only on the specified day_of_month."""
    start = date(2026, 8, 1)
    schedule = '{"freq":"monthly","day_of_month":15}'
    assert fires_on(schedule, date(2026, 8, 15), start) is True
    assert fires_on(schedule, date(2026, 8, 16), start) is False
    assert fires_on(schedule, date(2026, 9, 15), start) is True


def test_fires_on_once():
    """'once' schedule fires strictly on start_date."""
    start = date(2026, 8, 25)
    schedule = '{"freq":"once"}'
    assert fires_on(schedule, date(2026, 8, 25), start) is True
    assert fires_on(schedule, date(2026, 8, 26), start) is False


def test_fires_on_n_per_week():
    """n_per_week returns False for pre-materialization (on demand only)."""
    start = date(2026, 8, 1)
    schedule = '{"freq":"n_per_week","count":3}'
    assert fires_on(schedule, date(2026, 8, 25), start) is False


def test_fires_on_date_boundaries():
    """Fires strictly within [start_date, end_date]."""
    start = date(2026, 8, 10)
    end = date(2026, 8, 20)
    schedule = '{"freq":"daily"}'
    assert fires_on(schedule, date(2026, 8, 9), start, end) is False
    assert fires_on(schedule, date(2026, 8, 10), start, end) is True
    assert fires_on(schedule, date(2026, 8, 20), start, end) is True
    assert fires_on(schedule, date(2026, 8, 21), start, end) is False


def test_next_occurrence():
    """next_occurrence correctly identifies the next scheduled date."""
    start = date(2026, 8, 1)
    # Today is Monday 2026-08-24. Schedule is Tuesday & Thursday [1, 3]
    schedule = '{"freq":"weekly","days":[1,3]}'
    next_d = next_occurrence(schedule, after=date(2026, 8, 24), start_date=start)
    assert next_d == date(2026, 8, 25)  # Tuesday

    # After Tuesday, next should be Thursday
    next_d2 = next_occurrence(schedule, after=date(2026, 8, 25), start_date=start)
    assert next_d2 == date(2026, 8, 27)  # Thursday
