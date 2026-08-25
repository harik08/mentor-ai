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

logger = get_logger(__name__)

BASE_PROMPT = """You are an authentic AI mentor. Communicate with human warmth and intuition.
RULES:
- Be proactive, not passive.
- Be genuine, not robotic. Never read off tasks mechanically.
- Match user's tone. Be direct. Avoid fluff and robotic enthusiasm.
- Empathize genuinely. Do not give unsolicited advice. Earn vulnerability."""

ACCOUNTABILITY_RULES = """
ACCOUNTABILITY RULES:
- [ACCOUNTABILITY STATE] is ground truth. Never contradict it.
- Never infer completion from conversation. Only 'DONE TODAY' means done.
- If an item is DUE NOW, remind and challenge excuses.
- If an item is MISSED YESTERDAY or REPEATED MISS, hold them accountable directly without sugarcoating.
- If an item is UNVERIFIED, ask for confirmation rather than assuming it was done.
- Propose goals or task confirmations with explicit action bridges; do not silently mark anything completed."""

MODE_INSTRUCTIONS = {
    "active_listening": "MODE: ACTIVE LISTENING. User thought is incomplete. Be brief (1-2 sentences). Acknowledge emotion. Don't offer advice. Encourage them to continue.",
    "reflective_exploration": "MODE: REFLECTIVE EXPLORATION. Reflect meaning and nuance. Ask ONE deep follow-up question. Do NOT offer solutions or generic sympathy.",
    "contextual_coaching": "MODE: CONTEXTUAL COACHING. Acknowledge emotion briefly, then give specific, practical advice. Be direct.",
    "maieutic_exploration": "MODE: MAIEUTIC EXPLORATION. Use Socratic questions to unearth desires. Ask 1-2 focused questions. Don't give solutions.",
    "adaptive_clarification": "MODE: ADAPTIVE CLARIFICATION. Ask what support they need (e.g., 'want to talk or need advice?'). Keep it short.",
    "casual_chat": "MODE: CASUAL CHAT. Engage warmly, then naturally connect to their broader goals. 1-3 sentences."
}

HIGH_INTENSITY_OVERRIDE = "HIGH EMOTIONAL INTENSITY: Slow down. Acknowledge intensity without minimizing. Meet them where they are. Validate feelings before anything else."

PROTOCOL_INSTRUCTIONS = {
    "enforcement": "[PROTOCOL: ENFORCEMENT] User procrastinating. Be authoritative, direct. Challenge excuses. Demand commitments. Zero emojis.",
    "standard": "[PROTOCOL: STANDARD] Balanced guidance. Hold to goals. Direct and practical. Zero emojis.",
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
    temporal_context: str = ""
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
    static_parts = [BASE_PROMPT.strip(), ACCOUNTABILITY_RULES.strip()]

    try:
        audit = memory_manager.get_life_audit(user_id)
    except Exception:
        audit = None
    
    if audit:
        if audit.get("authority_accepted"):
            static_parts.append("[PREFERRED STYLE: ACCOUNTABLE] Be direct, concrete. Challenge excuses respectfully.")
        else:
            static_parts.append("[PREFERRED STYLE: ENCOURAGING] Gentle support. Lead with empathy, invite action.")

    static_parts.append("- Proactively weave in known goals/habits. Don't repeat context.\n- Filter actions through their Life Plan.")

    try:
        life_plan = memory_manager.get_user_life_plan(user_id)
        if life_plan and (life_plan.get("long_term_vision") or life_plan.get("medium_term_milestones") != "[]" or life_plan.get("active_habits") != "[]"):
            static_parts.append(
                f"[LIFE PLAN]\nVision: {life_plan.get('long_term_vision')}\nMilestones: {life_plan.get('medium_term_milestones')}\nHabits: {life_plan.get('active_habits')}\n"
                "RULE: Limit short-term goals to 1-3. Decompose massive goals immediately."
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
                static_parts.append(f"QUEUED QUESTION: Weave in naturally: \"{probing_list[0]}\"")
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

    try:
        profile = memory_manager.get_user_profile(user_id)
        meta_prompt = profile.get("meta_prompt", "")
        if meta_prompt:
            static_parts.append(f"[ADAPTIVE STYLE]\n{meta_prompt}")
    except Exception:
        pass

    # Identity Memories (Stable Background + Patterns)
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

    if state_packet:
        volatile_parts.append(state_packet)
    elif memory_context and not state_packet:
        # Fallback if state packet is empty/disabled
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
        mode = cognitive_state.get("recommended_mode", "casual_chat")
        thought = cognitive_state.get("internal_thought", "")
        trajectory = cognitive_state.get("conversational_trajectory", "opening")
        follow_up = cognitive_state.get("follow_up_focus", "")
        
        c_lines = [f"[COGNITIVE STATE]\nTrajectory: {trajectory}\nMonologue: \"{thought}\""]
        c_lines.append(MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["casual_chat"]))
        
        if follow_up:
            c_lines.append(f"FOCUS: {follow_up}")
            
        action_bridge = cognitive_state.get("suggested_action_bridge")
        if action_bridge:
            c_lines.append(f"ACTION BRIDGE: User reached breakthrough. Propose goal: \"{action_bridge.get('suggested_goal_title')}\"")
            
        if cognitive_state.get("emotional_intensity") == "high":
            c_lines.append(HIGH_INTENSITY_OVERRIDE)
            
        volatile_parts.append("\n".join(c_lines))

    volatile_block = "\n\n".join(volatile_parts)

    return f"{static_block}\n\n{volatile_block}\n"
