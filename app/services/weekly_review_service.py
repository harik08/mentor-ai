"""
app/services/weekly_review_service.py — Aggregates 7-day accountability metrics,
habit completion rates, day score distributions, and generates weekly executive reviews.
"""
from typing import Dict, Any, List, Optional
from datetime import date, timedelta
from app.utils.logger import get_logger
from app.utils.tz import today_ist
from app.memory.memory_manager import MemoryManager

logger = get_logger(__name__)


class WeeklyReviewService:
    def __init__(self, memory_manager: Optional[MemoryManager] = None):
        self.memory_manager = memory_manager or MemoryManager()

    def generate_weekly_review(self, user_id: int, end_date: Optional[str] = None) -> Dict[str, Any]:
        """Aggregate 7-day performance data and generate a structured review."""
        end_d = date.fromisoformat(end_date) if end_date else today_ist()
        start_d = end_d - timedelta(days=6)
        start_str = start_d.isoformat()
        end_str = end_d.isoformat()

        with self.memory_manager._get_connection() as conn:
            # 1. Checkin stats
            checkins = conn.execute('''
                SELECT date, checkin_type, day_score, primary_win, primary_blocker, tomorrow_top_priority, hours_slept, energy_level
                FROM daily_checkins
                WHERE user_id = ? AND date >= ? AND date <= ?
                ORDER BY date ASC
            ''', (user_id, start_str, end_str)).fetchall()

            total_checkin_count = len(checkins)
            scores = [c[2] for c in checkins if c[2] is not None]
            avg_day_score = round(sum(scores) / len(scores), 1) if scores else 0.0

            wins = [c[3] for c in checkins if c[3]]
            blockers = [c[4] for c in checkins if c[4]]

            # 2. Commitment instance stats (tasks & habits)
            instances = conn.execute('''
                SELECT status, count(*)
                FROM commitment_instances
                WHERE user_id = ? AND due_date >= ? AND due_date <= ?
                GROUP BY status
            ''', (user_id, start_str, end_str)).fetchall()

            status_counts = {r[0]: r[1] for r in instances}
            done_count = status_counts.get("done", 0)
            missed_count = status_counts.get("missed", 0)
            skipped_count = status_counts.get("skipped", 0)
            pending_count = status_counts.get("pending", 0)
            total_instances = sum(status_counts.values())

            completion_rate = (
                round((done_count / total_instances) * 100, 1)
                if total_instances > 0
                else 100.0
            )

            # 3. Streak data
            streak_row = conn.execute(
                "SELECT current_streak, longest_streak, perfect_days_count FROM accountability_streaks WHERE user_id = ?",
                (user_id,)
            ).fetchone()

            streak_data = {
                "current_streak": streak_row[0] if streak_row else 0,
                "longest_streak": streak_row[1] if streak_row else 0,
                "perfect_days_count": streak_row[2] if streak_row else 0,
            }

            return {
                "user_id": user_id,
                "period_start": start_str,
                "period_end": end_str,
                "total_checkins": total_checkin_count,
                "average_day_score": avg_day_score,
                "total_commitments_due": total_instances,
                "commitments_completed": done_count,
                "commitments_missed": missed_count,
                "commitments_skipped": skipped_count,
                "completion_rate_pct": completion_rate,
                "streak": streak_data,
                "notable_wins": wins[:5],
                "frequent_blockers": blockers[:5],
            }


weekly_review_service = WeeklyReviewService()
