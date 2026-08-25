"""
app/accountability/profile_metrics.py — Pure Python focus & cognitive profile metrics derivation.
Derives life balance, friction points, and consistency patterns directly from tracker & goal data.
"""
import sqlite3
import json
from typing import Optional, Dict, List, Any
from datetime import datetime, date, timedelta

from app.accountability import store
from app.utils.logger import get_logger

logger = get_logger(__name__)


def compute_life_balance(
    user_id: int,
    days: int = 30,
    db_path: Optional[str] = None
) -> Optional[Dict[str, int]]:
    """
    Computes per-category completion rate over the last `days` based on goals and commitments.
    Scaled 0-100. Categories with no data are omitted (never defaulted to arbitrary numbers).
    Returns None if no relevant activity data exists.
    """
    if db_path is None:
        db_path = store.DB_PATH

    cutoff_date = (date.today() - timedelta(days=days)).isoformat()
    category_counts: Dict[str, Dict[str, int]] = {}

    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            # Goal completion rates
            cursor = conn.execute(
                """
                SELECT category, status, progress
                FROM user_goals
                WHERE user_id = ? AND (created_at >= ? OR updated_at >= ?)
                """,
                (user_id, cutoff_date, cutoff_date)
            )
            for row in cursor.fetchall():
                cat = row["category"] or "General"
                if cat not in category_counts:
                    category_counts[cat] = {"total": 0, "completed_pts": 0}
                category_counts[cat]["total"] += 100
                if row["status"] == "completed":
                    category_counts[cat]["completed_pts"] += 100
                else:
                    try:
                        prog = float(row["progress"] or 0)
                        category_counts[cat]["completed_pts"] += int(min(100, max(0, prog)))
                    except Exception:
                        pass

            # Commitment instances completion rates by title/category
            cursor_inst = conn.execute(
                """
                SELECT c.title, ci.status
                FROM commitment_instances ci
                JOIN commitments c ON ci.commitment_id = c.id
                WHERE ci.user_id = ? AND ci.due_date >= ?
                """,
                (user_id, cutoff_date)
            )
            for row in cursor_inst.fetchall():
                # Derive simple domain from title if category is absent
                t = (row["title"] or "").lower()
                cat = "Health" if any(w in t for w in ["gym", "workout", "water", "walk", "sleep", "run", "yoga"]) else \
                      "Learning" if any(w in t for w in ["read", "study", "code", "learn", "course", "rust"]) else \
                      "Career" if any(w in t for w in ["work", "pr", "review", "standup", "client", "ship"]) else \
                      "Mindfulness" if any(w in t for w in ["meditat", "journal", "reflect", "breathe"]) else "Productivity"
                      
                if cat not in category_counts:
                    category_counts[cat] = {"total": 0, "completed_pts": 0}
                category_counts[cat]["total"] += 1
                if row["status"] == "done":
                    category_counts[cat]["completed_pts"] += 1

    except Exception as e:
        logger.error(f"Error computing life balance for user {user_id}: {e}")
        return None

    if not category_counts:
        return None

    result = {}
    for cat, data in category_counts.items():
        if data["total"] > 0:
            result[cat] = int(round((data["completed_pts"] / data["total"]) * 100)) if data["total"] < 100 else int(round(data["completed_pts"] / (data["total"] / 100)))
            result[cat] = min(100, max(0, result[cat]))

    return result if result else None


def compute_friction_points(
    user_id: int,
    db_path: Optional[str] = None
) -> List[str]:
    """
    Derives friction points from repeated misses, skips, and stalled goals.
    e.g. 'Gym: 4 misses in last 7 days', 'Learn Rust: Stalled for 12 days'.
    """
    if db_path is None:
        db_path = store.DB_PATH

    friction = []
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            # 1. Commitments with >= 2 misses in last 14 days
            cutoff_14d = (date.today() - timedelta(days=14)).isoformat()
            cursor = conn.execute(
                """
                SELECT c.title, COUNT(*) as miss_count
                FROM commitment_instances ci
                JOIN commitments c ON ci.commitment_id = c.id
                WHERE ci.user_id = ? AND ci.status = 'missed' AND ci.due_date >= ?
                GROUP BY c.id
                HAVING miss_count >= 2
                ORDER BY miss_count DESC
                """,
                (user_id, cutoff_14d)
            )
            for row in cursor.fetchall():
                friction.append(f"{row['title']}: {row['miss_count']} misses in last 14 days")

            # 2. Commitments with >= 2 skips in last 30 days
            cutoff_30d = (date.today() - timedelta(days=30)).isoformat()
            cursor_skip = conn.execute(
                """
                SELECT c.title, COUNT(*) as skip_count
                FROM commitment_instances ci
                JOIN commitments c ON ci.commitment_id = c.id
                WHERE ci.user_id = ? AND ci.status = 'skipped' AND ci.due_date >= ?
                GROUP BY c.id
                HAVING skip_count >= 2
                ORDER BY skip_count DESC
                """,
                (user_id, cutoff_30d)
            )
            for row in cursor_skip.fetchall():
                friction.append(f"{row['title']}: {row['skip_count']} skips in last 30 days")

            # 3. Active goals with 0 progress in >= 10 days
            cutoff_10d = (date.today() - timedelta(days=10)).isoformat()
            cursor_goals = conn.execute(
                """
                SELECT title, last_activity_at, created_at
                FROM user_goals
                WHERE user_id = ? AND status = 'active'
                  AND COALESCE(last_activity_at, created_at) <= ?
                """,
                (user_id, cutoff_10d)
            )
            for row in cursor_goals:
                friction.append(f"Goal '{row['title']}': No activity in > 10 days")

    except Exception as e:
        logger.error(f"Error computing friction points for user {user_id}: {e}")

    return friction


def compute_consistency(
    user_id: int,
    db_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Computes habit consistency metrics:
    - average current streak
    - total completions in 30 days
    - overall compliance rate
    """
    if db_path is None:
        db_path = store.DB_PATH

    consistency = {
        "avg_streak": 0.0,
        "total_done_30d": 0,
        "compliance_30d_pct": None
    }
    
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            # Average streak across active recurring commitments
            cursor_stk = conn.execute(
                "SELECT AVG(current_streak) FROM commitments WHERE user_id = ? AND is_active = 1 AND kind = 'habit'",
                (user_id,)
            )
            row_stk = cursor_stk.fetchone()
            if row_stk and row_stk[0] is not None:
                consistency["avg_streak"] = round(float(row_stk[0]), 1)

            # 30-day completion and compliance
            cutoff_30d = (date.today() - timedelta(days=30)).isoformat()
            cursor_inst = conn.execute(
                """
                SELECT 
                    SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) as done_count,
                    SUM(CASE WHEN status = 'missed' THEN 1 ELSE 0 END) as miss_count
                FROM commitment_instances
                WHERE user_id = ? AND due_date >= ?
                """,
                (user_id, cutoff_30d)
            )
            row_inst = cursor_inst.fetchone()
            if row_inst:
                done_c = row_inst["done_count"] or 0
                miss_c = row_inst["miss_count"] or 0
                consistency["total_done_30d"] = done_c
                if done_c + miss_c > 0:
                    consistency["compliance_30d_pct"] = int(round((done_c / (done_c + miss_c)) * 100))

    except Exception as e:
        logger.error(f"Error computing consistency for user {user_id}: {e}")

    return consistency
