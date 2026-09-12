import asyncio
import json
from datetime import datetime
from app.services.notification_service import send_push, is_quiet_hours
from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.services.router import llm_router
from app.services.daily_briefing_service import generate_daily_briefing
from app.config.settings import settings
from app.utils.tz import now_ist_naive
from app.utils.logger import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 300  # Check every 5 minutes

async def process_proactive_interventions(memory_manager: MemoryManager, task_service: TaskService):
    if not getattr(settings, "ACC_PROACTIVE_ENABLED", True):
        logger.debug("Proactive accountability disabled via settings.")
        return

    user_id = 12345  # Primary user context
    now = now_ist_naive()
    current_time_str = now.strftime("%H:%M")
    current_hour = now.hour

    if is_quiet_hours(now, user_id=user_id, memory_manager=memory_manager):
        logger.debug("Quiet hours active. Skipping proactive interventions.")
        return

    from app.accountability import store as acc_store
    max_daily = getattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", getattr(settings, "MAX_DAILY_PUSH_NOTIFICATIONS", 3))
    dispatched_today = acc_store.get_dispatched_push_count(user_id)
    if dispatched_today >= max_daily:
        logger.debug(f"Proactive daily limit reached ({dispatched_today}/{max_daily}). Skipping proactive interventions.")
        return

    # Enforce minimum cooldown between proactive dispatches (3 hours)
    last_dispatched = acc_store.get_last_dispatched_at(user_id)
    if last_dispatched:
        try:
            if isinstance(last_dispatched, str):
                dt_str = last_dispatched.replace("Z", "").replace(" ", "T")
                last_dt = datetime.fromisoformat(dt_str)
            else:
                last_dt = last_dispatched
            hours_since = (now - last_dt).total_seconds() / 3600.0
            if hours_since < 3.0:
                logger.debug(f"Proactive cooldown active ({hours_since:.1f}h < 3.0h). Skipping proactive interventions.")
                return
        except Exception as cd_err:
            logger.debug(f"Cooldown parse check error: {cd_err}")

    # 1. Fetch User Data
    audit = memory_manager.get_life_audit(user_id)
    waketime_str = audit.get("sleep_waketime", "08:00") if audit else "08:00"
    
    try:
        wake_hour = int(waketime_str.split(":")[0])
    except Exception:
        wake_hour = 8

    status_data = memory_manager.get_mentor_status(user_id)
    directives = status_data.get("directives", [])
    pending_directives = [d for d in directives if d.get("status") == "assigned"]

    # Hybrid Architecture: Always send proactive interventions to the Main Chat
    session_hash = f"main_chat_{user_id}"
    chat_history = memory_manager.get_session_history(session_hash, limit=5)

    # ---------------------------------------------
    # INTERVENTION 1: Daily Progress Briefing
    # ---------------------------------------------
    if wake_hour <= current_hour <= wake_hour + 1 and dispatched_today < max_daily:
        if not memory_manager.has_intervention_fired_today(user_id, "daily_briefing"):
            logger.info(f"Triggering Daily Progress Briefing for user {user_id}")
            try:
                briefing = await generate_daily_briefing(user_id, memory_manager)
                if briefing and briefing.get("message"):
                    msg = briefing["message"]
                    memory_manager.add_chat_message(
                        session_hash, "ai", msg, message_kind="proactive", proactive_type="daily_briefing"
                    )
                    memory_manager.log_proactive_intervention(user_id, "daily_briefing", msg)
                    await send_push(
                        user_id, "Your Daily Briefing", msg[:160],
                        tag="daily_briefing", task_service=task_service
                    )
                    dispatched_today += 1
            except Exception as e:
                logger.error(f"Error in daily briefing intervention: {e}")

    # ---------------------------------------------
    # INTERVENTION 2: Midday Directive Check
    # ---------------------------------------------
    if 13 <= current_hour <= 15 and pending_directives and dispatched_today < max_daily:
        if not memory_manager.has_intervention_fired_today(user_id, "midday_check"):
            logger.info(f"Triggering Midday Directive Check proactive intervention for user {user_id}")
            dir_text = pending_directives[0]["directive"]
            prompt = (
                f"You are an authoritative AI Mentor. It is midday. "
                f"The user has an unverified active directive: '{dir_text}'. "
                "Issue a direct, firm status check (2 sentences max). Demand to know if they have executed it or what their roadblock is. Zero emojis."
            )
            try:
                msg = await llm_router.get_response("Execute midday directive check.", prompt, chat_history=chat_history)
                memory_manager.add_chat_message(
                    session_hash, "ai", msg, message_kind="proactive", proactive_type="midday_check"
                )
                memory_manager.log_proactive_intervention(user_id, "midday_check", msg)
                await send_push(
                    user_id, "Directive Check", msg[:160],
                    tag="midday_check", task_service=task_service
                )
                dispatched_today += 1
            except Exception as e:
                logger.error(f"Error in midday directive check: {e}")

    # ---------------------------------------------
    # INTERVENTION 3: Escalating Silence Intercept
    # ---------------------------------------------
    if dispatched_today < max_daily:
        last_user_at = acc_store.get_last_user_message_at(user_id)
        if last_user_at:
            try:
                if isinstance(last_user_at, str):
                    dt_str = last_user_at.replace("Z", "").replace(" ", "T")
                    last_msg_dt = datetime.fromisoformat(dt_str)
                else:
                    last_msg_dt = last_user_at
                hours_silent = (now - last_msg_dt).total_seconds() / 3600.0
                days_silent = int(hours_silent // 24)

                tier = None
                if days_silent >= 7:
                    tier = ("silence_t4", "You have not spoken to them in over a week.")
                elif days_silent >= 4:
                    tier = ("silence_t3", f"They have been silent for {days_silent} days.")
                elif days_silent >= 2:
                    tier = ("silence_t2", f"They have been silent for {days_silent} days.")
                elif hours_silent >= 30:
                    tier = ("silence_t1", "They have been silent for more than a day.")

                # Avoid duplicate ping if accountability_scheduler already dispatched no_checkin today
                already_warned_inactivity = False
                try:
                    for s_tier in ["silence_t1", "silence_t2", "silence_t3", "silence_t4"]:
                        if memory_manager.has_intervention_fired_today(user_id, s_tier):
                            already_warned_inactivity = True
                            break
                    if not already_warned_inactivity:
                        today_events = acc_store.list_events(user_id, status="handled")
                        if any(e.get("event_type") == "no_checkin" for e in today_events):
                            already_warned_inactivity = True
                except Exception:
                    pass

                if tier and not already_warned_inactivity:
                    packet = ""
                    try:
                        from app.accountability.engine import compute_state
                        from app.accountability.context_packet import build_state_packet
                        packet = build_state_packet(user_id, compute_state(user_id))
                    except Exception:
                        pass

                    prompt = (
                        "You are their long-term personal mentor and you are responsible for their progress.\n"
                        f"{tier[1]} Do not greet them. Do not ask how they have been.\n"
                        "Open by naming the silence and what it is costing them, using the concrete facts below. "
                        "Reference at least one specific commitment, streak, or goal by name. "
                        "End with one direct demand for a status report on a named item. "
                        "3-5 sentences. Zero emojis. Zero pleasantries.\n\n"
                        f"{packet}"
                    )
                    msg = await llm_router.get_response(
                        "Execute silence intercept.", prompt, chat_history=chat_history
                    )
                    memory_manager.add_chat_message(
                        session_hash, "ai", msg, message_kind="proactive", proactive_type=tier[0]
                    )
                    memory_manager.log_proactive_intervention(user_id, tier[0], msg)
                    await send_push(
                        user_id, "Your mentor is waiting", msg[:160],
                        tag=tier[0], task_service=task_service, respect_quiet_hours=True
                    )
                    dispatched_today += 1
            except Exception as e:
                logger.error(f"Error in silence intercept: {e}")

    # ---------------------------------------------
    # INTERVENTION 4: Contextual Emotional Follow-Up
    # ---------------------------------------------
    if status_data.get("protocol") == "recovery" and dispatched_today < max_daily:
        if not memory_manager.has_intervention_fired_today(user_id, "emotional_followup"):
            logger.info(f"Triggering Contextual Emotional Follow-Up intervention for user {user_id}")
            prompt = (
                "You are an empathetic, grounded AI Mentor. "
                "The user recently experienced high emotional distress or burnout. "
                "Issue a warm, supportive, non-intrusive check-in (2 sentences max). "
                "Ask how they are feeling today and remind them that taking small steps is fine. Zero generic sympathy phrases."
            )
            try:
                msg = await llm_router.get_response("Execute emotional follow-up check.", prompt, chat_history=chat_history)
                memory_manager.add_chat_message(
                    session_hash, "ai", msg, message_kind="proactive", proactive_type="emotional_followup"
                )
                memory_manager.log_proactive_intervention(user_id, "emotional_followup", msg)
                await send_push(
                    user_id, "Mentor Check-In", msg[:160],
                    tag="emotional_followup", task_service=task_service
                )
                dispatched_today += 1
            except Exception as e:
                logger.error(f"Error in emotional follow-up check: {e}")

async def run_proactive_intervention_scheduler():
    logger.info("Proactive Intervention Scheduler started.")
    memory_manager = MemoryManager()
    task_service = TaskService()

    while True:
        try:
            await process_proactive_interventions(memory_manager, task_service)
        except asyncio.CancelledError:
            logger.info("Proactive Intervention Scheduler cancelled.")
            break
        except Exception as e:
            logger.error(f"Error in proactive intervention loop: {e}")

        await asyncio.sleep(CHECK_INTERVAL_SECONDS)

def start_proactive_intervention_scheduler() -> asyncio.Task:
    loop = asyncio.get_running_loop()
    return loop.create_task(run_proactive_intervention_scheduler())
