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

async def generate_daily_briefing(user_id: int, memory_manager: MemoryManager) -> dict:
    """Generates (or updates) today's daily briefing for the user using LLM and memory context."""
    today = datetime.now().strftime("%Y-%m-%d")
    
    audit = memory_manager.get_life_audit(user_id) or {}
    status_data = memory_manager.get_mentor_status(user_id) or {}
    directives = [d.get("directive") for d in status_data.get("directives", []) if d.get("status") == "assigned"]
    
    session_hash = f"main_chat_{user_id}"
    chat_history = memory_manager.get_session_history(session_hash, limit=5)
    
    prompt = (
        f"You are an authoritative AI Mentor. Generate a concise daily progress briefing for today ({today}).\n"
        f"User Life Goals / Audit context: {json.dumps(audit)}\n"
        f"Active Directives: {json.dumps(directives)}\n\n"
        "Respond in valid JSON with exactly the following fields:\n"
        "{\n"
        '  "progress_summary": "1-2 sentence evaluation of current status and focus",\n'
        '  "direction_note": "Key priority for today",\n'
        '  "suggested_actions": ["Action 1", "Action 2", "Action 3"],\n'
        '  "message": "Clear, direct motivational briefing paragraph for the user (zero emojis)."\n'
        "}\n"
        "Do not include markdown backticks around the JSON."
    )
    
    try:
        raw_response = await llm_router.get_response("Generate daily briefing.", prompt, chat_history=chat_history)
        cleaned = raw_response.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(cleaned)
        
        progress_summary = data.get("progress_summary", "Focus on executing core directives today.")
        direction_note = data.get("direction_note", "Maintain consistency across active goals.")
        suggested_actions = data.get("suggested_actions", [])
        message = data.get("message", raw_response)
        
        memory_manager.save_daily_briefing(
            user_id=user_id,
            briefing_date=today,
            progress_summary=progress_summary,
            direction_note=direction_note,
            suggested_actions_json=json.dumps(suggested_actions),
            message=message
        )
        
        return {
            "user_id": user_id,
            "briefing_date": today,
            "progress_summary": progress_summary,
            "direction_note": direction_note,
            "suggested_actions": suggested_actions,
            "message": message
        }
    except Exception as e:
        logger.error(f"Error generating daily briefing: {e}")
        fallback_msg = "Focus on executing your primary directives today. Maintain consistency and avoid distractions."
        fallback_briefing = {
            "user_id": user_id,
            "briefing_date": today,
            "progress_summary": "Focus on executing core directives today.",
            "direction_note": "Maintain consistency across active goals.",
            "suggested_actions": ["Complete key task", "Review daily goals"],
            "message": fallback_msg
        }
        try:
            memory_manager.save_daily_briefing(
                user_id=user_id,
                briefing_date=today,
                progress_summary=fallback_briefing["progress_summary"],
                direction_note=fallback_briefing["direction_note"],
                suggested_actions_json=json.dumps(fallback_briefing["suggested_actions"]),
                message=fallback_msg
            )
        except Exception:
            pass
        return fallback_briefing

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

    # Hybrid Architecture: Always send proactive interventions to the Main Chat
    session_hash = f"main_chat_{user_id}"
    chat_history = memory_manager.get_session_history(session_hash, limit=5)

    # ---------------------------------------------
    # INTERVENTION 1: Daily Progress Briefing
    # ---------------------------------------------
    if wake_hour <= current_hour <= wake_hour + 1:
        if not memory_manager.has_intervention_fired_today(user_id, "daily_briefing"):
            logger.info(f"Triggering Daily Progress Briefing for user {user_id}")
            try:
                briefing = await generate_daily_briefing(user_id, memory_manager)
                if briefing and briefing.get("message"):
                    msg = briefing["message"]
                    msg_content = f"[DAILY MENTOR BRIEFING]\n{msg}"
                    memory_manager.add_chat_message(session_hash, "ai", msg_content)
                    memory_manager.log_proactive_intervention(user_id, "daily_briefing", msg_content)
                    send_push_notification(user_id, task_service, "Your Daily Briefing", msg)
            except Exception as e:
                logger.error(f"Error in daily briefing intervention: {e}")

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
    sessions = memory_manager.get_user_sessions(user_id)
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
        for sub in subs:
            try:
                webpush(
                    subscription_info=sub,
                    data=json.dumps({"title": title, "body": body}),
                    vapid_private_key=settings.VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": settings.VAPID_SUBJECT}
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
