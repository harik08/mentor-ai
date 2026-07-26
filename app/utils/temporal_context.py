from datetime import datetime, timedelta, timezone
import sqlite3
from typing import Optional, Dict, Any, List
from app.utils.logger import get_logger

logger = get_logger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

def get_ist_now() -> datetime:
    """Returns current datetime in Indian Standard Time (IST - UTC+5:30) as a naive datetime."""
    return datetime.now(IST).replace(tzinfo=None)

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
        if isinstance(last_interaction_time, str):
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S.%f"):
                try:
                    last_dt = datetime.strptime(last_interaction_time.split("+")[0].split("Z")[0], fmt)
                    break
                except ValueError:
                    continue
            else:
                return "Recent"
        elif isinstance(last_interaction_time, datetime):
            last_dt = last_interaction_time
        else:
            return "Recent"
            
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
        elif seconds < 172800: # < 48 hours
            return "Yesterday"
        else:
            days = int(seconds // 86400)
            return f"{days} days ago"
    except Exception as e:
        logger.error(f"Error calculating elapsed time: {e}")
        return "Recent"

def get_imminent_schedule_descriptor(user_id: int, db_path: str = "app/db/memories.db") -> List[str]:
    """
    Retrieves pending tasks due soon or overdue for the user.
    """
    descriptors = []
    try:
        now = get_ist_now()
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM scheduled_tasks WHERE user_id = ? AND is_completed = 0 ORDER BY schedule_time ASC",
                (user_id,)
            )
            rows = cursor.fetchall()
            
            for row in rows:
                title = row["title"]
                sched_str = row["schedule_time"]
                if not sched_str:
                    continue
                    
                for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"):
                    try:
                        sched_dt = datetime.strptime(sched_str.split("+")[0].split("Z")[0], fmt)
                        break
                    except ValueError:
                        continue
                else:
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

def get_temporal_summary(user_id: int, last_message_time: Optional[Any] = None) -> str:
    """
    Constructs a comprehensive, humanized temporal summary prompt block.
    """
    now = get_ist_now()
    day_name = now.strftime("%A")
    date_str = now.strftime("%B %d, %Y")
    time_of_day = get_time_of_day_descriptor(now)
    gap_str = get_elapsed_time_descriptor(last_message_time)
    schedules = get_imminent_schedule_descriptor(user_id)
    
    summary = "[TEMPORAL & CALENDAR CONTEXT]\n"
    summary += f"- Timezone: Indian Standard Time (IST, UTC+5:30)\n"
    summary += f"- Current Date & Day: {day_name}, {date_str}\n"
    summary += f"- Time of Day: {time_of_day}\n"
    summary += f"- Exact Current Timestamp (IST): {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
    summary += f"- Time Elapsed Since Last Chat Interaction: {gap_str}\n"
    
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
        "- If returning after a long gap (e.g. days), welcome them back naturally as a friend would."
    )
    
    return summary
