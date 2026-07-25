import asyncio
import json
from datetime import datetime
from pywebpush import webpush, WebPushException
from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.services.router import llm_router
from app.config.settings import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 300  # Check every 5 minutes

async def process_proactive_interventions(memory_manager: MemoryManager, task_service: TaskService):
    user_id = 12345  # Primary user context
    now = datetime.now()
    current_time_str = now.strftime("%H:%M")
    current_hour = now.hour
    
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

    sessions = memory_manager.get_user_sessions(user_id)
    if not sessions:
        memory_manager.get_current_session(user_id)
        sessions = memory_manager.get_user_sessions(user_id)
    
    session_hash = sessions[0]["session_hash"] if sessions else "default"
    chat_history = memory_manager.get_session_history(session_hash, limit=5)

    # ---------------------------------------------
    # INTERVENTION 1: Morning Briefing
    # ---------------------------------------------
    if wake_hour <= current_hour <= wake_hour + 1:
        if not memory_manager.has_intervention_fired_today(user_id, "morning_briefing"):
            logger.info(f"Triggering Morning Briefing proactive intervention for user {user_id}")
            prompt = (
                "You are an authoritative AI Mentor. It is morning. "
                "Issue a sharp, direct morning briefing (2-3 sentences max). "
                "Remind the user of their core goals, set the expectation for daily discipline, "
                "and command them to report their action plan for today. Zero emojis, zero polite fluff."
            )
            try:
                msg = await llm_router.get_response("Execute morning briefing.", prompt, chat_history=chat_history)
                msg_content = f"[PROACTIVE MENTOR BRIEFING]\n{msg}"
                memory_manager.add_chat_message(session_hash, "ai", msg_content)
                memory_manager.log_proactive_intervention(user_id, "morning_briefing", msg_content)
                send_push_notification(user_id, task_service, "Morning Mentor Briefing", msg)
            except Exception as e:
                logger.error(f"Error in morning briefing intervention: {e}")

    # ---------------------------------------------
    # INTERVENTION 2: Midday Directive Check
    # ---------------------------------------------
    if 13 <= current_hour <= 15 and pending_directives:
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
                msg_content = f"[PROACTIVE DIRECTIVE CHECK]\n{msg}"
                memory_manager.add_chat_message(session_hash, "ai", msg_content)
                memory_manager.log_proactive_intervention(user_id, "midday_check", msg_content)
                send_push_notification(user_id, task_service, "Directive Check", msg)
            except Exception as e:
                logger.error(f"Error in midday directive check: {e}")

    # ---------------------------------------------
    # INTERVENTION 3: Anti-Ghosting Intercept
    # ---------------------------------------------
    if sessions and sessions[0].get("last_message_at"):
        try:
            last_msg_time = datetime.strptime(sessions[0]["last_message_at"].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S")
            hours_inactive = (now - last_msg_time).total_seconds() / 3600.0
            if hours_inactive >= 36:
                if not memory_manager.has_intervention_fired_today(user_id, "anti_ghosting"):
                    logger.info(f"Triggering Anti-Ghosting Intercept proactive intervention for user {user_id}")
                    prompt = (
                        "You are an authoritative AI Mentor. The user has been silent for over 36 hours. "
                        "Call out this ghosting behavior directly (2-3 sentences max). Warn them against slipping into avoidance and demand an immediate status report. Zero emojis."
                    )
                    msg = await llm_router.get_response("Execute anti-ghosting check.", prompt, chat_history=chat_history)
                    msg_content = f"[ANTI-GHOSTING INTERCEPT]\n{msg}"
                    memory_manager.add_chat_message(session_hash, "ai", msg_content)
                    memory_manager.log_proactive_intervention(user_id, "anti_ghosting", msg_content)
                    send_push_notification(user_id, task_service, "Mentor Check-In", msg)
        except Exception as e:
            logger.error(f"Error checking anti-ghosting threshold: {e}")

    # ---------------------------------------------
    # INTERVENTION 4: Contextual Emotional Follow-Up
    # ---------------------------------------------
    if status_data.get("protocol") == "recovery":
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
                msg_content = f"[PROACTIVE EMOTIONAL FOLLOW-UP]\n{msg}"
                memory_manager.add_chat_message(session_hash, "ai", msg_content)
                memory_manager.log_proactive_intervention(user_id, "emotional_followup", msg_content)
                send_push_notification(user_id, task_service, "Mentor Check-In", msg)
            except Exception as e:
                logger.error(f"Error in emotional follow-up check: {e}")

def send_push_notification(user_id: int, task_service: TaskService, title: str, body: str):
    """Sends Web Push notification to user's registered browser/mobile devices."""
    try:
        subs = task_service.get_push_subscriptions(user_id)
        if subs:
            from app.config.settings import get_vapid_credentials
            creds = get_vapid_credentials()
            for sub in subs:
                try:
                    webpush(
                        subscription_info=sub,
                        data=json.dumps({"title": title, "body": body}),
                        vapid_private_key=creds["private_key"],
                        vapid_claims={"sub": creds["subject"]}
                    )
                except WebPushException as ex:
                    logger.error(f"WebPush failed: {repr(ex)}")
    except Exception as err:
        logger.error(f"Error dispatching push notifications: {err}")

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
