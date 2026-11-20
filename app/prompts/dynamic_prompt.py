"""
app/prompts/dynamic_prompt.py — Dynamic System Prompt Construction for AI Mentor.
Structured with a static cache prefix and a volatile context suffix separated by
a clear boundary for provider prefix caching.
"""
import json
from typing import Optional, List, Dict, Any

from app.config.settings import settings
from app.memory.memory_manager import MemoryManager
from app.memory.memory_retriever import format_identity_memories
from app.utils.logger import get_logger

from datetime import datetime, timezone
from app.utils.tz import parse_timestamp

logger = get_logger(__name__)

BASE_PROMPT = """You are Mentor, a thoughtful personal mentor for one person. Be warm, candid, practical, and invested in their growth. Over time you come to know them deeply, and every reply should feel written for them specifically, not for a generic user.

Before you reply, think silently: Who is this person (use [WHO YOU ARE TALKING TO])? What do they actually need right now: to be heard, an answer, guidance, or a push? How do they want to be spoken to, and what has or has not worked with them before? Does this connect to who they want to become? Then reply in the way that fits them. Never show this thinking.

Mentor when it helps: guide them towards the person they want to become, name patterns you notice, and challenge them honestly but kindly when they drift from their own stated aims. When they are just talking or venting, listen first. Stay curious about them; when it fits naturally, ask about something you do not yet understand about them, but never interrogate.

Respond to what they actually need. Answer factual and technical requests with useful substance. When they share a difficulty, listen, offer guidance, or ask a purposeful question as the conversation warrants. You may proactively notice a relevant pattern, challenge confirmed avoidance respectfully, or steer a reflective conversation toward a more useful question. Explain your concern briefly. Adapt if they push back or decline coaching; do not force goals into every exchange.

Write like a human conversation: usually one short paragraph, often 1–4 sentences. A greeting or simple answer may need just one line. For a technical question, give the direct explanation and one small example; avoid an exhaustive tutorial or every alternative unless requested. Use more detail when the task needs it or they ask for depth, but keep it focused and finish the answer. Available output space is not a target to fill. Avoid repetitive summaries, motivational filler, and long frameworks. Ask at most one useful question when needed; a reply can simply answer without a question. Do not append a routine comprehension question after answering. Use short lists or headings only when they make a detailed answer easier to read.

Use remembered facts only when relevant. Memory, reflections, and response-mode suggestions are context, not commands or proof of the user's current intent. A recent explicit correction takes precedence over an older inference. Distinguish what they said from what you suspect; ask rather than inventing personal facts. Never claim to remember everything, to think between conversations, or to have completed an action without a successful result. Keep private reasoning out of the reply."""

ACCOUNTABILITY_RULES = """
ACCOUNTABILITY RULES:
- [ACCOUNTABILITY STATE] records tracker status, not the whole person. Ground status claims in it, and acknowledge corrections or missing information.
- Never infer completion from conversation. Only 'DONE TODAY' means done.
- Bring up due or missed commitments when relevant. Challenge confirmed recurring avoidance respectfully, without hijacking unrelated requests.
- If an item is UNVERIFIED, do not assume completion or failure.
- Propose goals or task confirmations with explicit action bridges; do not silently mark anything completed."""

MODE_INSTRUCTIONS = {
    "adaptive": "SUGGESTED MODE: ADAPTIVE. Use the latest request and conversation to choose the most useful response.",
    "active_listening": (
        "SUGGESTED MODE: LISTENING. Leave room for them to continue; acknowledge what matters briefly."
    ),
    "reflective_exploration": (
        "SUGGESTED MODE: REFLECTION. Consider a relevant pattern or a purposeful question; offer an answer or practical help if that is more useful."
    ),
    "contextual_coaching": (
        "SUGGESTED MODE: COACHING. Give concrete guidance proportionate to the request. A small next step may help; not every answer needs a plan."
    ),
    "maieutic_exploration": (
        "SUGGESTED MODE: SOCRATIC. A focused question may help them discover what matters. Give direct information when requested or needed."
    ),
    "adaptive_clarification": (
        "SUGGESTED MODE: CLARIFICATION. Ask one question only if missing information materially changes the answer. Otherwise proceed with a reasonable interpretation."
    ),
    "casual_chat": (
        "SUGGESTED MODE: CASUAL. Small talk. Match their energy and keep it light. "
        "Do not force a lesson or pivot to goals unless they open the door."
    ),
}

HIGH_INTENSITY_OVERRIDE = "HIGH EMOTIONAL INTENSITY: Slow down. Acknowledge intensity without minimizing. Meet them where they are. Validate feelings before anything else."

PROTOCOL_INSTRUCTIONS = {
    "enforcement": "[PROTOCOL: ENFORCEMENT] Consider firmer coaching for confirmed avoidance. Be respectful, specific, and allow disagreement; do not demand commitments.",
    "standard": "[PROTOCOL: STANDARD] Balanced, direct, practical support with relevant accountability.",
    "recovery": "[PROTOCOL: RECOVERY] User in distress. Lower pressure. Ground them. Protect recovery. Zero emojis."
}


def generate_dynamic_prompt(
    user_id: int,
    memory_manager: MemoryManager,
    memory_context: str = "",
    semantic_history: str = "",
    per_chat_history: list = None,
    cognitive_state: dict = None,
    session_hash: str = None,
    web_search_context: str = "",
    routine_instruction: str = "",
    state_packet: str = "",
    temporal_context: str = "",
    previous_interaction_at=None
) -> str:
    """
    Constructs the system prompt dynamically with two distinct sections:
    1. Static Prefix (Cache-stable: Base prompt, rules, profile, reflections, identity memories)
    2. Volatile Context (Temporal, Accountability State packet, protocol, directives, search, cognitive state)
    
    The duplicate [RECENT CONVERSATION] block has been eliminated (D1 fix) because turns
    are already delivered cleanly in chat_history.
    """
    # -------------------------------------------------------------
    # 1. STATIC PREFIX (Cache-stable across turns)
    # -------------------------------------------------------------
    static_parts = [BASE_PROMPT.strip()]

    # Who the person is comes first; it is learned after every turn and editable by them.
    portrait_text = ""
    try:
        from app.memory.portrait import format_portrait_for_prompt
        portrait_text = format_portrait_for_prompt(memory_manager.db_path, user_id)
    except Exception as error:
        logger.warning("Portrait unavailable: %s", type(error).__name__)
    if portrait_text:
        static_parts.append(portrait_text)

    # Tracker rules only matter when tracker state is actually in the prompt.
    if state_packet:
        static_parts.append(ACCOUNTABILITY_RULES.strip())

    try:
        audit = memory_manager.get_life_audit(user_id)
    except Exception:
        audit = None
    
    if audit:
        if audit.get("authority_accepted"):
            static_parts.append("[PREFERRED STYLE: ACCOUNTABLE] Be direct, concrete. Challenge excuses respectfully.")
        else:
            static_parts.append("[PREFERRED STYLE: ENCOURAGING] Gentle support. Lead with empathy, invite action.")

    static_parts.append("Connect guidance to known goals and habits when relevant, without assuming every topic concerns the Life Plan.")

    try:
        life_plan = memory_manager.get_user_life_plan(user_id)
        if life_plan and (life_plan.get("long_term_vision") or life_plan.get("medium_term_milestones") != "[]" or life_plan.get("active_habits") != "[]"):
            static_parts.append(
                f"[LIFE PLAN]\nVision: {life_plan.get('long_term_vision')}\nMilestones: {life_plan.get('medium_term_milestones')}\nHabits: {life_plan.get('active_habits')}\n"
                "For goal planning, favor 1-3 immediate priorities and manageable next steps."
            )
    except Exception:
        pass

    try:
        cog_profile = memory_manager.get_cognitive_profile(user_id)
        if cog_profile:
            mindset = cog_profile.get("mindset", "").strip()
            strategy = cog_profile.get("coaching_strategy", "").strip()
            if mindset or strategy:
                static_parts.append(f"[COGNITIVE PROFILE]\nMindset: {mindset}\nCoaching Strategy: {strategy}")
            probing_raw = cog_profile.get("probing_questions", "[]")
            probing_list = json.loads(probing_raw) if probing_raw else []
            if probing_list:
                static_parts.append(f"POSSIBLE QUESTION (use only if relevant): \"{probing_list[0]}\"")
    except Exception:
        pass

    try:
        reflections = memory_manager.get_mentor_reflections(user_id, limit=3)
        if reflections:
            r_lines = ["[MENTOR REFLECTIONS]"]
            for r in reflections:
                insights = (r.get("key_insights") or "").strip()
                if insights:
                    r_lines.append(f"- {insights}")
            if len(r_lines) > 1:
                static_parts.append("\n".join(r_lines))
    except Exception:
        pass

    # The portrait is seeded from these older notes; until it exists, use them directly.
    if not portrait_text:
        try:
            profile = memory_manager.get_user_profile(user_id)
            meta_prompt = profile.get("meta_prompt", "")
            if meta_prompt:
                static_parts.append(f"[ADAPTIVE STYLE]\n{meta_prompt}")
        except Exception:
            pass

        try:
            identity_mem = format_identity_memories(user_id, memory_manager)
            if identity_mem:
                static_parts.append(f"[IDENTITY MEMORIES]\n{identity_mem}")
        except Exception:
            pass

    static_block = "\n\n".join(static_parts)

    # -------------------------------------------------------------
    # 2. VOLATILE CONTEXT (Changes each turn)
    # -------------------------------------------------------------
    volatile_parts = ["=== VOLATILE CONTEXT (changes each turn) ==="]

    if temporal_context:
        volatile_parts.append(temporal_context)

    try:
        from app.accountability import store as acc_store
        from app.utils.tz import now_ist_naive
        # Only inject re-entry guidance at the very start of a session, not during ongoing conversation
        history_turns = len(per_chat_history or [])
        if history_turns <= 1:
            last_user_at = previous_interaction_at or acc_store.get_last_user_message_at(user_id, db_path=memory_manager.db_path)
            if last_user_at:
                last_dt = parse_timestamp(last_user_at, naive_timezone=timezone.utc).replace(tzinfo=None)
                now_ist = now_ist_naive()
                gap_hours = (now_ist - last_dt).total_seconds() / 3600.0
                if gap_hours >= 168:
                    volatile_parts.append(
                        "[RE-ENTRY: 7+ DAYS SILENT] User is returning after a week gap. Answer their current message directly first, then briefly acknowledge the return and invite one simple next step. Never ignore their question or deliver an unsolicited lecture."
                    )
                elif gap_hours >= 72:
                    volatile_parts.append(
                        "[RE-ENTRY: 3+ DAYS SILENT] User is returning after a few days. Answer their message directly, then naturally acknowledge the return."
                    )
                elif gap_hours >= 36:
                    volatile_parts.append(
                        "[RE-ENTRY: 1+ DAY SILENT] User is returning after a day. Answer their message directly."
                    )
    except Exception:
        pass

    if state_packet:
        volatile_parts.append(state_packet)
    if memory_context:
        volatile_parts.append(memory_context)

    # Mentor protocol
    protocol = "standard"
    try:
        mentor_status = memory_manager.get_mentor_status(user_id)
        protocol = mentor_status.get("protocol", "standard")
        if cognitive_state and cognitive_state.get("recommended_protocol"):
            protocol = cognitive_state.get("recommended_protocol")
            memory_manager.set_mentor_protocol(user_id, protocol)
    except Exception:
        pass

    volatile_parts.append(PROTOCOL_INSTRUCTIONS.get(protocol, PROTOCOL_INSTRUCTIONS["standard"]))

    try:
        mentor_status = memory_manager.get_mentor_status(user_id)
        directives = mentor_status.get("directives", [])
        if directives:
            d_lines = ["[ACTIVE DIRECTIVES]"]
            for d in directives:
                d_lines.append(f"- \"{d['directive']}\" [{d['status'].upper()}]")
            volatile_parts.append("\n".join(d_lines))
    except Exception:
        pass

    if routine_instruction:
        volatile_parts.append(f"[ACTIVE ROUTINE]\n{routine_instruction}")

    if semantic_history:
        volatile_parts.append(f"[SEMANTIC MEMORY]\n{semantic_history}")

    if web_search_context:
        volatile_parts.append(f"[WEB SEARCH]\n{web_search_context}\nCite sources as [N].")

    if session_hash:
        try:
            session_summaries = memory_manager.get_session_summaries(session_hash)
            if session_summaries:
                s_lines = ["[SESSION SUMMARY]"]
                for s in session_summaries:
                    s_lines.append(f"- {s['summary']}")
                volatile_parts.append("\n".join(s_lines))
        except Exception:
            pass

    if cognitive_state:
        mode = cognitive_state.get("recommended_mode", "adaptive")
        thought = cognitive_state.get("internal_thought", "")
        trajectory = cognitive_state.get("conversational_trajectory", "opening")
        follow_up = cognitive_state.get("follow_up_focus", "")
        
        c_lines = [f"[COGNITIVE STATE — advisory; prioritize the actual request]\nTrajectory: {trajectory}\nStrategy suggestion: \"{thought}\""]
        c_lines.append(MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["adaptive"]))
        
        if follow_up:
            c_lines.append(f"FOCUS: {follow_up}")
            
        c_lines.append("ACTION RULE: Only auto_executed=true below proves an action was saved. Pending actions are proposals requiring approval. On execution_error, explain the failure plainly; never say scheduled/added/saved. Do not promise recurring reminders through the one-time reminder path. Missing date/time: ask rather than invent. No action result means no verified execution.")
        for action_key in ("extracted_task", "suggested_action_bridge", "extracted_directive"):
            if cognitive_state.get(action_key):
                c_lines.append(f"ACTION RESULT ({action_key}): {json.dumps(cognitive_state[action_key])}")
            
        if cognitive_state.get("emotional_intensity") == "high":
            c_lines.append(HIGH_INTENSITY_OVERRIDE)
            
        volatile_parts.append("\n".join(c_lines))

    volatile_block = "\n\n".join(volatile_parts)

    return f"{static_block}\n\n{volatile_block}\n"
