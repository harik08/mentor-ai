"""
tests/test_context_packet.py — Tests for the State Packet builder and token accounting (Phase P7).
"""
import pytest
from app.accountability.models import AccountabilityState
from app.accountability.context_packet import build_state_packet
from app.utils.tokens import count_tokens, section_report


def test_empty_state_renders_two_lines():
    """Empty state produces a clean 2-line header + summary block."""
    state = AccountabilityState(date="2026-08-25")
    packet = build_state_packet(user_id=1, state=state)
    lines = packet.strip().split("\n")
    assert len(lines) == 2
    assert "[ACCOUNTABILITY STATE | 2026-08-25 Tue]" in lines[0]
    assert "TODAY 0/0 done | 7d compliance --" in lines[1]
    assert "MISSED YESTERDAY" not in packet
    assert "STREAKS" not in packet


def test_packet_omits_empty_sections():
    """Sections with zero items are completely omitted rather than printing 'none'."""
    state = AccountabilityState(
        date="2026-08-25",
        due_today=[{"title": "Code", "due_time": "09:00", "current_streak": 2}],
        compliance_7d=0.85
    )
    packet = build_state_packet(user_id=1, state=state)
    assert "DUE NOW: Code 09:00 (pending, streak 2)" in packet
    assert "7d compliance 85%" in packet
    assert "MISSED YESTERDAY" not in packet
    assert "DEADLINES" not in packet
    assert "STALLED" not in packet


def test_unverified_formatting():
    """Unverified unknown instances show warning clause."""
    state = AccountabilityState(
        date="2026-08-25",
        unresolved=[{"title": "Evening Run", "due_date": "2026-08-23"}]
    )
    packet = build_state_packet(user_id=1, state=state)
    assert "UNVERIFIED: Evening Run (2026-08-23) - never confirmed, do NOT assume" in packet


def test_heavy_fixture_stays_within_budget():
    """Heavy state with 20 items stays strictly <= 450 tokens."""
    state = AccountabilityState(
        date="2026-08-25",
        due_today=[{"title": f"Habit {i}", "due_time": f"{i:02d}:00", "current_streak": i} for i in range(10)],
        completed_today=[{"title": f"Done Habit {i}"} for i in range(5)],
        missed_yesterday=[{"title": f"Missed Habit {i}"} for i in range(4)],
        repeated_failures=[{"title": f"Failing Habit {i}", "miss_count": 4} for i in range(3)],
        streaks=[{"title": f"Streak {i}", "current_streak": 10 + i} for i in range(8)],
        upcoming_deadlines=[{"title": f"Project {i}", "deadline_date": "2026-08-27"} for i in range(5)],
        stalled_goals=[{"title": f"Goal {i}"} for i in range(4)],
        unresolved=[{"title": f"Unverified {i}", "due_date": "2026-08-22"} for i in range(4)],
        last_checkin_hours=6.0,
        compliance_7d=0.72
    )
    packet = build_state_packet(user_id=1, state=state, max_tokens=450)
    tokens = count_tokens(packet)
    assert tokens <= 450


def test_section_report_token_accounting():
    """section_report accurately counts tokens per section."""
    sections = {
        "header": "System instruction and rules for mentor persona.",
        "packet": "[ACCOUNTABILITY STATE | 2026-08-25 Tue]\nTODAY 1/2 done",
        "history": "User: Hello\nAI: Hi there, let's get to work."
    }
    report = section_report(sections)
    assert "header" in report
    assert "packet" in report
    assert "history" in report
    total_reported = sum(report.values())
    joined_text = "\n".join(sections.values())
    total_direct = count_tokens(joined_text)
    # Token counting across sections should match within ±15%
    assert abs(total_reported - total_direct) <= 5


def test_active_goals_include_new_and_relevant_priorities_without_mutating_backlog():
    goals = [{'id': i, 'title': f'Older priority {i}', 'created_at': '2020-01-01'} for i in range(130)]
    goals[0]['title'] = 'Practice clarinet'
    goals.append({'id': 131, 'title': 'New Python project', 'created_at': '2026-10-08'})
    state = AccountabilityState(date='2026-10-08', active_goals=goals)
    packet = build_state_packet(user_id=1, state=state, query='Help with clarinet practice')
    selected = packet.split('SELECTED SAVED GOALS')[1]
    assert 'Practice clarinet' in selected and 'New Python project' in selected
    assert selected.count(' | ') == 4
    assert len(state.active_goals) == 131
