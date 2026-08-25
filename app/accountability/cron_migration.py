"""
app/accountability/cron_migration.py — One-shot migration converting legacy cron_expression
scheduled_tasks into modern commitments with schedule_json DSL.
"""
import sys
import os
import json
import sqlite3
from typing import Optional, Tuple, Dict, Any, List
from datetime import date

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.utils.logger import get_logger

logger = get_logger(__name__)


def cron_to_schedule(expr: str) -> Optional[Tuple[Dict[str, Any], str]]:
    """
    Parses a standard 5-field cron expression ('m h dom mon dow') into
    our schedule_json DSL dict and an 'HH:MM' time_of_day string.
    
    Returns (schedule_dict, time_of_day) or None if unparseable / unsupported.
    
    Day of week conversion:
    Cron dow: 0=Sun, 1=Mon, 2=Tue, 3=Wed, 4=Thu, 5=Fri, 6=Sat (or 7=Sun).
    DSL dow:  0=Mon, 1=Tue, 2=Wed, 3=Thu, 4=Fri, 5=Sat, 6=Sun.
    Formula:  (cron_dow + 6) % 7
    """
    if not expr or not isinstance(expr, str):
        return None
    
    parts = expr.strip().split()
    if len(parts) != 5:
        return None
    
    m_str, h_str, dom_str, mon_str, dow_str = parts
    
    # Hour and minute must be exact integers (no ranges or step values)
    try:
        m = int(m_str)
        h = int(h_str)
        if not (0 <= m <= 59 and 0 <= h <= 23):
            return None
        time_of_day = f"{h:02d}:{m:02d}"
    except ValueError:
        return None
    
    # Month must be wildcard
    if mon_str != "*":
        return None
    
    # Case 1: Daily 'm h * * *'
    if dom_str == "*" and dow_str == "*":
        return ({"freq": "daily"}, time_of_day)
    
    # Case 2: Weekdays 'm h * * 1-5'
    if dom_str == "*" and dow_str == "1-5":
        return ({"freq": "weekdays"}, time_of_day)
    
    # Case 3: Specific days of week 'm h * * 1,3,5' or individual day 'm h * * 1'
    if dom_str == "*" and dow_str != "*":
        # Cannot contain step like */2
        if "/" in dow_str or "-" in dow_str:
            return None
        try:
            raw_dows = [int(d.strip()) for d in dow_str.split(",") if d.strip()]
            dsl_dows = []
            for d in raw_dows:
                if not (0 <= d <= 7):
                    return None
                # Standardize 7 (Sun) to 0
                d_std = 0 if d == 7 else d
                # Convert 0=Sun..6=Sat to 0=Mon..6=Sun
                dsl_dow = (d_std + 6) % 7
                if dsl_dow not in dsl_dows:
                    dsl_dows.append(dsl_dow)
            dsl_dows.sort()
            return ({"freq": "weekly", "days": dsl_dows}, time_of_day)
        except ValueError:
            return None
    
    # Case 4: Monthly on day of month 'm h D * *'
    if dom_str != "*" and dow_str == "*":
        if "/" in dom_str or "-" in dom_str or "," in dom_str:
            return None
        try:
            dom = int(dom_str)
            if not (1 <= dom <= 31):
                return None
            return ({"freq": "monthly", "day_of_month": dom}, time_of_day)
        except ValueError:
            return None
    
    return None


def migrate_cron_tasks(user_id: Optional[int] = None, dry_run: bool = False, db_path: str = "app/db/memories.db") -> Dict[str, Any]:
    """
    Scans scheduled_tasks for rows with a non-empty cron_expression and a NULL
    migrated_commitment_id. Converts parseable cron rows into commitments.
    
    Additive & safe: original scheduled_tasks rows are preserved and stamped with
    migrated_commitment_id.
    """
    report = {
        "migrated": 0,
        "skipped": 0,
        "unparseable": []
    }
    
    today_str = date.today().isoformat()
    
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            # Check if columns exist
            cursor = conn.execute("PRAGMA table_info(scheduled_tasks)")
            cols = [r[1] for r in cursor.fetchall()]
            if "cron_expression" not in cols or "migrated_commitment_id" not in cols:
                return report
            
            query = "SELECT * FROM scheduled_tasks WHERE cron_expression IS NOT NULL AND TRIM(cron_expression) != '' AND migrated_commitment_id IS NULL"
            params = []
            if user_id is not None:
                query += " AND user_id = ?"
                params.append(user_id)
                
            cursor = conn.execute(query, tuple(params))
            rows = cursor.fetchall()
            
            for row in rows:
                task_id = row["id"]
                u_id = row["user_id"]
                title = row["title"]
                desc = row["description"] or ""
                cron_expr = row["cron_expression"]
                
                parsed = cron_to_schedule(cron_expr)
                if not parsed:
                    report["unparseable"].append({
                        "id": task_id,
                        "title": title,
                        "cron_expression": cron_expr
                    })
                    report["skipped"] += 1
                    continue
                
                schedule_dict, time_of_day = parsed
                schedule_json = json.dumps(schedule_dict)
                
                if not dry_run:
                    ins_cursor = conn.execute('''
                        INSERT INTO commitments 
                        (user_id, title, description, kind, source, schedule_json, time_of_day, start_date, is_active)
                        VALUES (?, ?, ?, 'habit', 'user', ?, ?, ?, 1)
                    ''', (u_id, title, desc, schedule_json, time_of_day, today_str))
                    new_commitment_id = ins_cursor.lastrowid
                    
                    conn.execute(
                        "UPDATE scheduled_tasks SET migrated_commitment_id = ? WHERE id = ?",
                        (new_commitment_id, task_id)
                    )
                
                report["migrated"] += 1
                
            if not dry_run:
                conn.commit()
                
    except Exception as e:
        logger.error(f"Error during cron task migration: {e}")
        
    return report


if __name__ == "__main__":
    dry_run_flag = "--dry-run" in sys.argv
    res = migrate_cron_tasks(dry_run=dry_run_flag)
    print(json.dumps(res, indent=2))
