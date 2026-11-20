"""
app/accountability/context_packet.py â€” Builds the compact, token-budgeted State Packet.
Target â‰¤ 450 tokens. Pure Python formatting with degradation ladder.
"""
from typing import Optional, Dict, Any, List
from datetime import date, datetime
import re
from dataclasses import replace

from app.config.settings import settings
from app.utils.tokens import count_tokens
from app.accountability.models import AccountabilityState
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _render_packet(
    state: AccountabilityState,
    max_streaks: int = 10,
    max_deadlines: int = 10,
    max_unverified: int = 5,
    include_stalled: bool = True,
    include_streaks: bool = True,
    include_deadlines: bool = True,
    include_done_today: bool = True
) -> str:
    """Renders the packet lines given section inclusion and limit flags."""
    try:
        d = date.fromisoformat(state.date)
        day_str = f"{state.date} {d.strftime('%a')}"
    except Exception:
        day_str = state.date
        
    lines = [f"[ACCOUNTABILITY STATE | {day_str}]"]
    
    # 1. Summary line
    total_today = len(state.due_today) + len(state.completed_today)
    done_today_count = len(state.completed_today)
    if state.compliance_7d is not None:
        comp_str = f"{int(round(state.compliance_7d * 100))}%"
    else:
        comp_str = "--"
    lines.append(f"TODAY {done_today_count}/{total_today} done | 7d compliance {comp_str}")
    if state.active_goals:
        lines.append('SELECTED SAVED GOALS (subset; confirm current priorities): ' + ' | '.join(
            goal.get('title', '') for goal in state.active_goals))
    
    # 2. DUE NOW
    if state.due_today:
        for timing, label in (('now', 'DUE NOW'), ('overdue', 'DUE TIME PASSED (completion unconfirmed)'), ('later', 'DUE LATER'), ('today', 'ANYTIME TODAY')):
            items_str = []
            for it in state.due_today:
                if it.get('timing', 'now') != timing:
                    continue
                t = it.get("title", "")
                due = f" {it['due_time']}" if it.get("due_time") else ""
                stk = f", streak {it['current_streak']}" if it.get("current_streak", 0) > 0 else ""
                items_str.append(f"{t}{due} (pending{stk})")
            if items_str:
                lines.append(f"{label}: {' | '.join(items_str)}")
        
    # 3. DONE TODAY
    if include_done_today and state.completed_today:
        done_titles = [it.get("title", "") for it in state.completed_today]
        lines.append(f"DONE TODAY: {' | '.join(done_titles)}")
        
    # 4. MISSED YESTERDAY
    if state.missed_yesterday:
        miss_titles = [it.get("title", "") for it in state.missed_yesterday]
        lines.append(f"MISSED YESTERDAY: {' | '.join(miss_titles)}")
        
    # 5. REPEATED MISS
    if state.repeated_failures:
        rep_strs = [f"{it.get('title', '')} x{it.get('miss_count', 0)}" for it in state.repeated_failures]
        lines.append(f"REPEATED MISS: {' | '.join(rep_strs)}")
        
    # 6. STREAKS
    if include_streaks and state.streaks:
        streak_strs = [f"{it.get('title', '')} {it.get('current_streak', 0)}d" for it in state.streaks[:max_streaks]]
        lines.append(f"STREAKS: {' | '.join(streak_strs)}")
        
    # 7. DEADLINES
    if include_deadlines and state.upcoming_deadlines:
        dl_strs = []
        for dl in state.upcoming_deadlines[:max_deadlines]:
            t = dl.get("title", "")
            dl_date = dl.get("deadline_date", "")
            try:
                days_left = (date.fromisoformat(dl_date) - date.fromisoformat(state.date)).days
                dl_strs.append(f'"{t}" in {days_left}d')
            except Exception:
                dl_strs.append(f'"{t}" on {dl_date}')
        lines.append(f"DEADLINES: {' | '.join(dl_strs)}")
        
    # 8. STALLED GOALS
    if include_stalled and state.stalled_goals:
        stalled_strs = [f'"{g.get("title", "")}"' for g in state.stalled_goals]
        lines.append(f"STALLED: {' | '.join(stalled_strs)}")
        
    # 9. UNVERIFIED
    if state.unresolved:
        unv_strs = [f"{u.get('title', '')} ({u.get('due_date', '')})" for u in state.unresolved[:max_unverified]]
        lines.append(f"UNVERIFIED: {' | '.join(unv_strs)} - never confirmed, do NOT assume")
        
    # 10. LAST CHECK-IN
    if state.last_checkin_hours is not None:
        lines.append(f"LAST CHECK-IN: {state.last_checkin_hours:.1f}h ago")
        
    return "\n".join(lines)


def build_state_packet(
    user_id: int,
    state: AccountabilityState,
    max_tokens: Optional[int] = None,
    query: str = ''
) -> str:
    """
    Builds a concise, structured markdown/plain-text block representing current state.
    Enforces token budget via laddered degradation.
    """
    if max_tokens is None:
        max_tokens = getattr(settings, "STATE_PACKET_TOKEN_BUDGET", 450)
    terms = set(re.findall(r'\w{3,}', query.lower())) - set('the and for you your goal goals what how can want help'.split())
    # Keep the complete backlog in storage; send only relevant/recent candidates.
    ranked = sorted(state.stalled_goals, key=lambda goal: (
        len(terms & set(re.findall(r'\w{3,}', goal.get('title', '').lower()))),
        goal.get('last_activity_at') or goal.get('created_at') or '', goal.get('id', 0)), reverse=True)
    active = sorted(state.active_goals, key=lambda goal: (
        len(terms & set(re.findall(r'\w{3,}', goal.get('title', '').lower()))),
        goal.get('updated_at') or goal.get('created_at') or '', goal.get('id',0)), reverse=True)[:5]
    state = replace(state, active_goals=active, stalled_goals=[goal for goal in ranked if goal.get('id') not in {g.get('id') for g in active}][:5])
        
    # Step 0: Full render
    packet = _render_packet(state)
    if count_tokens(packet) <= max_tokens:
        return packet
        
    # Step 1: Drop completed goals / trim streaks to top 2
    packet = _render_packet(state, max_streaks=2)
    if count_tokens(packet) <= max_tokens:
        return packet
        
    # Step 2: Trim upcoming deadlines to top 2
    packet = _render_packet(state, max_streaks=2, max_deadlines=2)
    if count_tokens(packet) <= max_tokens:
        return packet
        
    # Step 3: Trim overdue and unverified to 2
    packet = _render_packet(state, max_streaks=2, max_deadlines=2, max_unverified=2)
    if count_tokens(packet) <= max_tokens:
        return packet
        
    # Step 4: Drop stalled goals & streaks entirely
    packet = _render_packet(state, include_streaks=False, include_stalled=False, max_deadlines=1, max_unverified=1)
    if count_tokens(packet) <= max_tokens:
        return packet
        
    # Retain complete sections instead of cutting status text mid-sentence.
    packet = _render_packet(
        state,
        include_streaks=False,
        include_stalled=False,
        include_deadlines=False,
        include_done_today=False,
        max_unverified=1
    )
    lines = packet.splitlines()
    kept = []
    for line in lines:
        if count_tokens('\n'.join([*kept, line])) <= max_tokens:
            kept.append(line)
    return '\n'.join(kept)
