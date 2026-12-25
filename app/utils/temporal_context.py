from datetime import datetime, timezone
from contextlib import closing
from app.config.paths import DB_PATH
from app.utils.chat_time import duration, relative_day, today_line
from app.utils.tz import now_ist_naive, parse_timestamp
import sqlite3
from typing import Optional, Dict, Any, List
from app.utils.logger import get_logger

logger = get_logger(__name__)

def get_ist_now() -> datetime:
    """Returns current datetime in Indian Standard Time (IST - UTC+5:30) as a naive datetime."""
    return now_ist_naive()

def get_time_of_day_descriptor(dt: Optional[datetime] = None) -> str:
    """
    Returns a human-readable time-of-day category and formatted time string.
    """
    if dt is None:
        dt = get_ist_now()
    
    hour = dt.hour
    formatted_time = dt.strftime("%I:%M %p").lstrip('0')
    
    if 4 <= hour < 8:
        period = "Early Morning"
    elif 8 <= hour < 12:
        period = "Morning"
    elif 12 <= hour < 17:
        period = "Afternoon"
    elif 17 <= hour < 21:
        period = "Evening"
    elif 21 <= hour < 24:
        period = "Late Night"
    else: # 0 <= hour < 4
        period = "Late Night / Early Hours"
        
    return f"{period} ({formatted_time})"

def get_elapsed_time_descriptor(last_interaction_time: Optional[Any]) -> str:
    """
    Calculates human-readable elapsed time since the user's last chat message.
    """
    if not last_interaction_time:
        return "First conversation or new thread session"
    
    try:
        now = get_ist_now()
        last_dt = parse_timestamp(last_interaction_time, naive_timezone=timezone.utc).replace(tzinfo=None)

        diff = now - last_dt
        seconds = diff.total_seconds()
        
        if seconds < 0:
            return "Just now"
        elif seconds < 900: # < 15 mins
            return "Just now (within the last 15 minutes)"
        elif seconds < 3600: # < 1 hour
            mins = int(seconds // 60)
            return f"About {mins} minutes ago"
        elif seconds < 86400: # < 24 hours
            hours = int(seconds // 3600)
            if hours == 1:
                return "1 hour ago"
            return f"{hours} hours ago"
        return f"{duration(diff)} ago"
    except Exception as e:
        logger.error(f"Error calculating elapsed time: {e}")
        return "Recent"


def describe_last_chat(last_interaction_time: Optional[Any], now: Optional[datetime] = None) -> str:
    """'Friday 28 Nov, 2:49 AM IST (2 days 20 hours ago)' for the owner's previous message, or ''."""
    if not last_interaction_time:
        return ""
    try:
        last = parse_timestamp(last_interaction_time, naive_timezone=timezone.utc).replace(tzinfo=None)
        seconds = max(0, ((now or get_ist_now()) - last).total_seconds())
        days, hours = int(seconds // 86400), int(seconds % 86400 // 3600)
        plural = lambda n, word: f"{n} {word}{'' if n == 1 else 's'}"
        if days:
            ago = f"{plural(days, 'day')} {plural(hours, 'hour')} ago"
        else:
            ago = f"{plural(hours, 'hour')} ago" if hours else "less than an hour ago"
        when = relative_day(last, now or get_ist_now()) + ", " + last.strftime("%A %d %b, ") + last.strftime("%I:%M %p").lstrip("0") + " IST"
        return f"{when} ({ago})"
    except Exception as e:
        logger.warning(f"Could not describe last chat time: {e}")
        return ""


def get_imminent_schedule_descriptor(user_id: int, db_path: str = DB_PATH) -> List[str]:
    """
    Retrieves pending tasks due soon or overdue for the user.
    """
    descriptors = []
    try:
        now = get_ist_now()
        with closing(sqlite3.connect(db_path)) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM scheduled_tasks WHERE user_id = ? AND is_completed = 0 AND COALESCE(status, 'pending') NOT IN ('skipped', 'done') ORDER BY schedule_time ASC",
                (user_id,)
            )
            rows = cursor.fetchall()
            
            for row in rows:
                title = row["title"]
                sched_str = row["schedule_time"]
                if not sched_str:
                    continue
                    
                try:
                    sched_dt = parse_timestamp(sched_str).replace(tzinfo=None)
                except (ValueError, TypeError):
                    continue

                diff = sched_dt - now
                hours_diff = diff.total_seconds() / 3600.0
                
                if hours_diff < 0:
                    abs_hours = int(abs(hours_diff))
                    if abs_hours == 0:
                        descriptors.append(f"OVERDUE: \"{title}\" (due just moments ago)")
                    else:
                        descriptors.append(f"OVERDUE: \"{title}\" (was due {abs_hours}h ago)")
                elif hours_diff <= 24:
                    if hours_diff < 1:
                        mins = int(hours_diff * 60)
                        descriptors.append(f"DUE SOON: \"{title}\" (due in {mins} minutes)")
                    else:
                        hours = int(hours_diff)
                        descriptors.append(f"SCHEDULED TODAY/SOON: \"{title}\" (due in {hours} hours)")
    except Exception as e:
        logger.error(f"Error retrieving schedule descriptors: {e}")
        
    return descriptors

def get_temporal_summary(user_id: int, last_message_time: Optional[Any] = None, db_path: str = DB_PATH) -> str:
    """
    Constructs a comprehensive, humanized temporal summary prompt block.
    """
    now = get_ist_now()
    day_name = now.strftime("%A")
    date_str = now.strftime("%B %d, %Y")
    time_of_day = get_time_of_day_descriptor(now)
    gap_str = get_elapsed_time_descriptor(last_message_time)
    schedules = get_imminent_schedule_descriptor(user_id, db_path=db_path)
    
    summary = "[TEMPORAL & CALENDAR CONTEXT]\n"
    summary += f"- Timezone: Indian Standard Time (IST, UTC+5:30)\n"
    summary += f"- Current Date & Day: {day_name}, {date_str}\n"
    summary += f"- Time of Day: {time_of_day}\n"
    summary += f"- Exact Current Timestamp (IST): {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
    summary += f"- Time Elapsed Since Last Chat Interaction: {gap_str}\n"
    last_line = describe_last_chat(last_message_time, now)
    if last_line:
        summary += f"- Last Time They Talked To You: {last_line}\n"
    
    if today_line(now):
        summary += f"- {today_line(now)}\n"

    if schedules:
        summary += "- Imminent / Overdue Schedule Items:\n"
        for item in schedules:
            summary += f"  * {item}\n"
    else:
        summary += "- Imminent Schedule Items: None right now.\n"
        
    summary += (
        "\nHUMAN TEMPORAL GUIDANCE:\n"
        "- Use this temporal context to understand the user's real-world environment naturally.\n"
        "- Do NOT cite raw timestamps, ISO strings, or system metrics to the user.\n"
        "- Adapt to the user's personal lifestyle and sleep/wake habits learned from memory, without making rigid generic assumptions.\n"
        "- Each of their messages starts with a [time] note added by the app, not typed by them. Use it to know what was said just now, "
        "earlier today or days ago, and read 'today', 'tonight' and 'tomorrow' from the day that message was sent. Never write such a "
        "note in your reply, and do not announce how long it has been unless it matters.\n"
        "- If you do suggest something, never set it for a time that has already passed. The time notes are not a reason to plan their day: "
        "a short greeting or update still gets a short reply.\n"
        "- When they ask when you last talked, or you mention it, use 'Last Time They Talked To You' exactly; never guess a day."
    )
    
    return summary
