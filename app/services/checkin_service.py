"""
app/services/checkin_service.py — Daily Accountability & Life Ticker Service.
Manages daily check-ins (morning/midday/evening), streak calculation,
nudge delivery/response tracking, and life ticker countdowns.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, date, timedelta
from app.utils.logger import get_logger
from app.utils.tz import now_ist_naive, today_ist, now_iso
from app.memory.memory_manager import MemoryManager

logger = get_logger(__name__)


class CheckinService:
    def __init__(self, memory_manager: Optional[MemoryManager] = None):
        self.memory_manager = memory_manager or MemoryManager()

    def save_daily_checkin(
        self,
        user_id: int,
        checkin_type: str,
        target_date: Optional[str] = None,
        day_score: int = 5,
        primary_win: str = "",
        primary_blocker: str = "",
        tomorrow_top_priority: str = "",
        hours_slept: float = 0.0,
        energy_level: int = 3,
        notes: str = ""
    ) -> Dict[str, Any]:
        """Save a daily check-in and update accountability streaks."""
        checkin_date = target_date or today_ist().isoformat()
        now_ts = now_iso()

        with self.memory_manager._get_connection() as conn:
            conn.execute('''
                INSERT INTO daily_checkins (
                    user_id, date, checkin_type, completed_at, day_score,
                    primary_win, primary_blocker, tomorrow_top_priority,
                    hours_slept, energy_level, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, date, checkin_type) DO UPDATE SET
                    completed_at = excluded.completed_at,
                    day_score = excluded.day_score,
                    primary_win = excluded.primary_win,
                    primary_blocker = excluded.primary_blocker,
                    tomorrow_top_priority = excluded.tomorrow_top_priority,
                    hours_slept = excluded.hours_slept,
                    energy_level = excluded.energy_level,
                    notes = excluded.notes
            ''', (
                user_id, checkin_date, checkin_type, now_ts, day_score,
                primary_win, primary_blocker, tomorrow_top_priority,
                hours_slept, energy_level, notes
            ))

            # Mark any pending nudges for this user/date/type as completed
            conn.execute('''
                UPDATE checkin_nudges
                SET status = 'completed', responded_at = ?
                WHERE user_id = ? AND date = ? AND nudge_type = ?
            ''', (now_ts, user_id, checkin_date, checkin_type))

            # Update accountability streaks
            self._update_streak(conn, user_id, checkin_date, day_score)

        return {
            "status": "success",
            "user_id": user_id,
            "date": checkin_date,
            "checkin_type": checkin_type,
            "completed_at": now_ts
        }

    def _update_streak(self, conn, user_id: int, checkin_date_str: str, day_score: int):
        """Update or initialize accountability streak for user."""
        row = conn.execute(
            "SELECT current_streak, longest_streak, last_checkin_date, total_checkins, perfect_days_count FROM accountability_streaks WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        checkin_d = date.fromisoformat(checkin_date_str)
        is_perfect_day = day_score >= 8

        if not row:
            # First checkin ever
            current_streak = 1
            longest_streak = 1
            total_checkins = 1
            perfect_days = 1 if is_perfect_day else 0
            conn.execute('''
                INSERT INTO accountability_streaks (
                    user_id, current_streak, longest_streak, last_checkin_date,
                    total_checkins, perfect_days_count, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (user_id, current_streak, longest_streak, checkin_date_str, total_checkins, perfect_days))
            return

        curr_streak = row[0]
        longest_streak = row[1]
        last_date_str = row[2]
        total_checkins = row[3] + 1
        perfect_days = row[4] + (1 if is_perfect_day else 0)

        if not last_date_str:
            new_streak = 1
        else:
            last_d = date.fromisoformat(last_date_str)
            diff = (checkin_d - last_d).days
            if diff == 0:
                # Same day additional checkin
                new_streak = curr_streak
            elif diff == 1:
                # Consecutive day
                new_streak = curr_streak + 1
            else:
                # Streak broken
                new_streak = 1

        new_longest = max(longest_streak, new_streak)

        conn.execute('''
            UPDATE accountability_streaks
            SET current_streak = ?,
                longest_streak = ?,
                last_checkin_date = ?,
                total_checkins = ?,
                perfect_days_count = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
        ''', (new_streak, new_longest, checkin_date_str, total_checkins, perfect_days, user_id))

    def get_checkin_status(self, user_id: int, target_date: Optional[str] = None) -> Dict[str, Any]:
        """Return today's completed checkins, streak info, and pending nudges."""
        check_date = target_date or today_ist().isoformat()

        with self.memory_manager._get_connection() as conn:
            # Get checkins for date
            checkins = conn.execute('''
                SELECT checkin_type, completed_at, day_score, primary_win,
                       primary_blocker, tomorrow_top_priority, hours_slept,
                       energy_level, notes
                FROM daily_checkins
                WHERE user_id = ? AND date = ?
            ''', (user_id, check_date)).fetchall()

            completed_map = {}
            for c in checkins:
                completed_map[c[0]] = {
                    "completed_at": c[1],
                    "day_score": c[2],
                    "primary_win": c[3],
                    "primary_blocker": c[4],
                    "tomorrow_top_priority": c[5],
                    "hours_slept": c[6],
                    "energy_level": c[7],
                    "notes": c[8]
                }

            # Get streak info
            streak_row = conn.execute(
                "SELECT current_streak, longest_streak, total_checkins, perfect_days_count FROM accountability_streaks WHERE user_id = ?",
                (user_id,)
            ).fetchone()

            streak_data = {
                "current_streak": streak_row[0] if streak_row else 0,
                "longest_streak": streak_row[1] if streak_row else 0,
                "total_checkins": streak_row[2] if streak_row else 0,
                "perfect_days_count": streak_row[3] if streak_row else 0,
            }

            # Get pending nudges
            nudges = conn.execute('''
                SELECT id, nudge_type, scheduled_time, status
                FROM checkin_nudges
                WHERE user_id = ? AND date = ? AND status IN ('pending', 'delivered')
            ''', (user_id, check_date)).fetchall()

            pending_nudges = [{"id": n[0], "type": n[1], "scheduled_time": n[2], "status": n[3]} for n in nudges]

            return {
                "user_id": user_id,
                "date": check_date,
                "completed_checkins": completed_map,
                "streak": streak_data,
                "pending_nudges": pending_nudges,
                "is_morning_completed": "morning" in completed_map,
                "is_midday_completed": "midday" in completed_map,
                "is_evening_completed": "evening" in completed_map,
            }

    def get_life_ticker_data(self, user_id: int) -> Dict[str, Any]:
        """Compute the live waking window, progress percentage, active phase, and seconds remaining."""
        now = now_ist_naive()
        today = today_ist()

        # Fetch sleep/wake times from user_life_audit
        with self.memory_manager._get_connection() as conn:
            audit = conn.execute(
                "SELECT sleep_bedtime, sleep_waketime FROM user_life_audit WHERE user_id = ?",
                (user_id,)
            ).fetchone()

        bedtime_str = (audit[0] if audit and audit[0] else "23:30").strip()
        waketime_str = (audit[1] if audit and audit[1] else "07:30").strip()

        try:
            wake_h, wake_m = map(int, waketime_str.split(":"))
        except Exception:
            wake_h, wake_m = 7, 30

        try:
            bed_h, bed_m = map(int, bedtime_str.split(":"))
        except Exception:
            bed_h, bed_m = 23, 30

        wake_dt = datetime(today.year, today.month, today.day, wake_h, wake_m)
        if bed_h < wake_h or (bed_h == wake_h and bed_m <= wake_m):
            # Bedtime crosses midnight
            bed_dt = datetime(today.year, today.month, today.day, bed_h, bed_m) + timedelta(days=1)
        else:
            bed_dt = datetime(today.year, today.month, today.day, bed_h, bed_m)

        total_waking_seconds = max(1.0, (bed_dt - wake_dt).total_seconds())

        if now < wake_dt:
            # Pre-wake / early morning
            seconds_remaining = (wake_dt - now).total_seconds()
            progress_pct = 0.0
            phase = "sleep"
            phase_label = "Rest & Sleep Phase"
            time_left_label = f"Wake-up in {int(seconds_remaining // 3600)}h {int((seconds_remaining % 3600) // 60)}m"
        elif now > bed_dt:
            # Past bedtime
            seconds_remaining = 0.0
            progress_pct = 100.0
            phase = "wind_down"
            phase_label = "Overtime / Night Phase"
            time_left_label = "Day window completed"
        else:
            # Active waking window
            elapsed_seconds = (now - wake_dt).total_seconds()
            seconds_remaining = max(0.0, (bed_dt - now).total_seconds())
            progress_pct = min(100.0, round((elapsed_seconds / total_waking_seconds) * 100, 1))

            curr_h = now.hour
            if curr_h < wake_h + 2:
                phase = "morning_ritual"
                phase_label = "🌅 Morning Routine & Activation"
            elif curr_h < 13:
                phase = "deep_work"
                phase_label = "⚡ Prime Deep Work Block"
            elif curr_h < 15:
                phase = "midday_sync"
                phase_label = "☀️ Midday Recalibration"
            elif curr_h < 19:
                phase = "afternoon_sprint"
                phase_label = "🚀 Afternoon Execution"
            elif curr_h < bed_h - 1:
                phase = "evening_closeout"
                phase_label = "🌙 Evening Close-out Ritual"
            else:
                phase = "wind_down"
                phase_label = "🧘 Wind-down & Sleep Prep"

            hours_left = int(seconds_remaining // 3600)
            mins_left = int((seconds_remaining % 3600) // 60)
            time_left_label = f"{hours_left}h {mins_left}m remaining today"

        return {
            "current_time": now.strftime("%H:%M:%S"),
            "current_date": today.isoformat(),
            "waketime": waketime_str,
            "bedtime": bedtime_str,
            "phase": phase,
            "phase_label": phase_label,
            "progress_pct": progress_pct,
            "seconds_remaining": int(seconds_remaining),
            "time_left_label": time_left_label,
            "total_waking_hours": round(total_waking_seconds / 3600.0, 1),
        }

    def get_checkin_history(self, user_id: int, days: int = 7) -> List[Dict[str, Any]]:
        """Return history of daily checkins and scores over the last N days."""
        with self.memory_manager._get_connection() as conn:
            rows = conn.execute('''
                SELECT date, checkin_type, completed_at, day_score,
                       primary_win, primary_blocker, tomorrow_top_priority,
                       hours_slept, energy_level, notes
                FROM daily_checkins
                WHERE user_id = ?
                ORDER BY date DESC, completed_at DESC
                LIMIT ?
            ''', (user_id, days * 3)).fetchall()

            return [
                {
                    "date": r[0],
                    "checkin_type": r[1],
                    "completed_at": r[2],
                    "day_score": r[3],
                    "primary_win": r[4],
                    "primary_blocker": r[5],
                    "tomorrow_top_priority": r[6],
                    "hours_slept": r[7],
                    "energy_level": r[8],
                    "notes": r[9]
                }
                for r in rows
            ]

    def log_nudge(self, user_id: int, nudge_type: str, scheduled_time: str) -> int:
        """Schedule or log a checkin nudge."""
        check_date = today_ist().isoformat()
        with self.memory_manager._get_connection() as conn:
            cursor = conn.execute('''
                INSERT INTO checkin_nudges (user_id, date, nudge_type, scheduled_time, delivered_at, status)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, 'delivered')
            ''', (user_id, check_date, nudge_type, scheduled_time))
            return cursor.lastrowid

    def respond_nudge(self, nudge_id: int, action: str = "completed") -> bool:
        """Mark a nudge as dismissed or completed."""
        with self.memory_manager._get_connection() as conn:
            conn.execute('''
                UPDATE checkin_nudges
                SET status = ?, responded_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (action, nudge_id))
            return True


checkin_service = CheckinService()
