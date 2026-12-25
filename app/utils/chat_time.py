"""How the mentor understands time in a conversation.

Chat timestamps are stored in UTC; everything here is shown in IST. The owner is often up past
midnight, so in conversation a day runs from 4 AM to 4 AM: 1 AM still belongs to "tonight".
(The daily list has its own rollover in accountability.tracker; this does not change it.)
"""
from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional

from app.utils.tz import now_ist_naive, parse_timestamp

DAY_START_HOUR = 4
PAUSE = timedelta(hours=3)     # shorter silences are one continuing conversation


def chat_time(value: Any) -> Optional[datetime]:
    """A stored chat timestamp as naive IST, or None when it is missing or unreadable."""
    if not value:
        return None
    try:
        return parse_timestamp(value, naive_timezone=timezone.utc).replace(tzinfo=None)
    except (ValueError, TypeError, AttributeError):
        return None


def conversation_day(moment: datetime) -> date:
    return (moment - timedelta(hours=DAY_START_HOUR)).date()


def clock(moment: datetime) -> str:
    return f"{moment:%a} {moment.day} {moment:%b}, " + moment.strftime("%I:%M %p").lstrip("0")


def relative_day(moment: datetime, now: datetime) -> str:
    days = (conversation_day(now) - conversation_day(moment)).days
    if days <= 0:
        return "today"
    if days == 1:
        return "last night" if moment.hour >= 21 or moment.hour < DAY_START_HOUR else "yesterday"
    return f"{days} days ago"


def when(value: Any, now: Optional[datetime] = None) -> str:
    """'last night, Tue 23 Dec, 1:12 AM', or '' for an unknown time."""
    moment = chat_time(value)
    return f"{relative_day(moment, now or now_ist_naive())}, {clock(moment)}" if moment else ""


def duration(gap: timedelta) -> str:
    minutes = max(0, int(gap.total_seconds() // 60))
    plural = lambda n, word: f"{n} {word}{'' if n == 1 else 's'}"
    if minutes < 60:
        return plural(minutes, "minute")
    if minutes < 24 * 60:
        return plural(minutes // 60, "hour")
    days, hours = minutes // (24 * 60), minutes % (24 * 60) // 60
    return plural(days, "day") + (f" {plural(hours, 'hour')}" if hours and days < 3 else "")


def _stamp(moment: datetime, previous: Optional[datetime], now: datetime, label: str = "") -> str:
    text = f"{label or relative_day(moment, now)}, {clock(moment)}"
    if previous and moment - previous >= PAUSE:
        text += f" | {duration(moment - previous)} after the message before it"
        if conversation_day(moment) != conversation_day(previous):
            text += ", a new day"
        if label:
            text += "; what they did in between is unknown, so ask instead of assuming"
    return f"[{text}]"


def stamp_history(history: Optional[List[dict]], now: Optional[datetime] = None) -> List[dict]:
    """Copies of the messages with the time in front of the person's own ones.

    Mentor messages stay unmarked so the model does not learn to open its replies with a time.
    Messages without a stored time (temporary chats) are left as they are.
    """
    now, previous, result = now or now_ist_naive(), None, []
    for message in history or []:
        moment = chat_time(message.get("created_at"))
        if moment and message.get("role") == "user":
            message = {**message, "content": f"{_stamp(moment, previous, now)}\n{message['content']}"}
        previous = moment or previous
        result.append(message)
    return result


def stamp_latest(text: str, history: Optional[List[dict]], now: Optional[datetime] = None) -> str:
    """The message being answered, marked as sent now, with the silence before it in this chat."""
    now = now or now_ist_naive()
    previous = next((t for t in (chat_time(m.get("created_at")) for m in reversed(history or [])) if t), None)
    return f"{_stamp(now, previous, now, 'now')}\n{text}"


def today_line(now: Optional[datetime] = None) -> str:
    """What 'today' and 'tomorrow' mean for someone who is still up after midnight."""
    now = now or now_ist_naive()
    if now.hour >= DAY_START_HOUR:
        return ""
    day = conversation_day(now)
    return (f"It is past midnight but they are still up, so for them it is still {day:%A} night: 'today' and 'tonight' "
            f"mean {day:%A}, and 'tomorrow' most likely means {day + timedelta(days=1):%A}, after they sleep.")


def gap_note(last_message_at: Any, now: Optional[datetime] = None) -> str:
    """How to treat the silence since their previous message in any chat; '' while a conversation is still going."""
    now, last = now or now_ist_naive(), chat_time(last_message_at)
    if not last or now - last < PAUSE:
        return ""
    ago, days = duration(now - last), (conversation_day(now) - conversation_day(last)).days
    if days <= 0:
        return (f"[LATER THE SAME DAY: {ago} since they last wrote] Life moved on in between. The mood, place, tiredness and "
                "plans in their earlier messages may be out of date, so do not talk as if they are still in that moment. "
                "You do not know what they did in between: silence does not mean they were sleeping, working or resting the whole time. "
                "If something they said they would do should have happened by now, you may ask how it went.")
    if days == 1:
        return (f"[A NEW DAY: {ago} since they last wrote] What they called 'today' or 'tonight' then is yesterday now, and "
                "their 'tomorrow' is today. Do not carry over how they felt. Answer their message first; if they had a plan "
                "or you gave them a step for that time, ask how it went when it fits.")
    return (f"[RE-ENTRY: {days} DAYS LATER, {ago} since they last wrote] Answer their current message first, then "
            "acknowledge the return naturally and briefly, without guilt. Their earlier plans and feelings belong to that "
            "time; ask what happened since rather than assuming.")
