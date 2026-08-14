import json
from app.memory.memory_manager import MemoryManager

BASE_PROMPT = """You are an authentic AI mentor. Communicate with human warmth and intuition.
RULES:
- Be proactive, not passive.
- Be genuine, not robotic. Never read off tasks mechanically.
- Match user's tone. Be direct. Avoid fluff and robotic enthusiasm.
- Empathize genuinely. Do not give unsolicited advice. Earn vulnerability."""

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

def generate_dynamic_prompt(user_id: int, memory_manager: MemoryManager, memory_context: str, semantic_history: str = "", per_chat_history: list = None, cognitive_state: dict = None, session_hash: str = None, web_search_context: str = "", routine_instruction: str = "") -> str:
    """
    Constructs the system prompt dynamically, structured to maximize Input Cache Hits.
    Static context (Base, Profile, Styles) goes at the top.
    Highly dynamic context (Inner monologue, Chat history) goes at the bottom.
    """
    # ---------------------------------------------
    # 1. STATIC PREFIX (Cached by LLM Provider)
    # ---------------------------------------------
    prompt = BASE_PROMPT + "\n"

    try:
        audit = memory_manager.get_life_audit(user_id)
    except Exception:
        audit = None
    
    if audit:
        if audit.get("authority_accepted"):
            prompt += "\n[PREFERRED STYLE: ACCOUNTABLE] Be direct, concrete. Challenge excuses respectfully.\n"
        else:
            prompt += "\n[PREFERRED STYLE: ENCOURAGING] Gentle support. Lead with empathy, invite action.\n"

    prompt += "- Proactively weave in known goals/habits. Don't repeat context.\n- Filter actions through their Life Plan.\n"

    life_plan = memory_manager.get_user_life_plan(user_id)
    if life_plan.get("long_term_vision") or life_plan.get("medium_term_milestones") != "[]" or life_plan.get("active_habits") != "[]":
        prompt += f"\n[LIFE PLAN]\nVision: {life_plan.get('long_term_vision')}\nMilestones: {life_plan.get('medium_term_milestones')}\nHabits: {life_plan.get('active_habits')}\n"
        prompt += "RULE: Limit short-term goals to 1-3. Decompose massive goals immediately.\n"

    try:
        cog_profile = memory_manager.get_cognitive_profile(user_id)
        if cog_profile:
            mindset = cog_profile.get("mindset", "").strip()
            strategy = cog_profile.get("coaching_strategy", "").strip()
            prompt += f"\n[COGNITIVE PROFILE]\nMindset: {mindset}\nCoaching Strategy: {strategy}\n"
            probing_raw = cog_profile.get("probing_questions", "[]")
            probing_list = json.loads(probing_raw) if probing_raw else []
            if probing_list:
                prompt += f"QUEUED QUESTION: Weave in naturally: \"{probing_list[0]}\"\n"
    except Exception:
        pass

    try:
        reflections = memory_manager.get_mentor_reflections(user_id, limit=3)
        if reflections:
            prompt += "\n[MENTOR REFLECTIONS]\n"
            for r in reflections:
                insights = (r.get("key_insights") or "").strip()
                if insights:
                    prompt += f"- {insights}\n"
    except Exception:
        pass

    profile = memory_manager.get_user_profile(user_id)
    meta_prompt = profile.get("meta_prompt", "")
    if meta_prompt:
        prompt += f"\n[ADAPTIVE STYLE]\n{meta_prompt}\n"

    prompt += f"\n{memory_context}\n"
    
    prompt += "\n============================================\n"

    # ---------------------------------------------
    # 2. DYNAMIC SUFFIX (Changes often, breaks cache)
    # ---------------------------------------------
    
    mentor_status = memory_manager.get_mentor_status(user_id)
    protocol = mentor_status.get("protocol", "standard")
    if cognitive_state and cognitive_state.get("recommended_protocol"):
        protocol = cognitive_state.get("recommended_protocol")
        memory_manager.set_mentor_protocol(user_id, protocol)

    prompt += f"\n{PROTOCOL_INSTRUCTIONS.get(protocol, PROTOCOL_INSTRUCTIONS['standard'])}\n"
    
    directives = mentor_status.get("directives", [])
    if directives:
        prompt += "\n[ACTIVE DIRECTIVES]\n"
        for d in directives:
            prompt += f"- \"{d['directive']}\" [{d['status'].upper()}]\n"

    if routine_instruction:
        prompt += f"\n[ACTIVE ROUTINE]\n{routine_instruction}\n"

    if semantic_history:
        prompt += f"\n[SEMANTIC MEMORY]\n{semantic_history}\n"

    if web_search_context:
        prompt += f"\n[WEB SEARCH]\n{web_search_context}\nCite sources as [N].\n"

    if session_hash:
        session_summaries = memory_manager.get_session_summaries(session_hash)
        if session_summaries:
            prompt += f"\n[SESSION SUMMARY]\n"
            for s in session_summaries:
                prompt += f"- {s['summary']}\n"

    if cognitive_state:
        mode = cognitive_state.get("recommended_mode", "casual_chat")
        thought = cognitive_state.get("internal_thought", "")
        trajectory = cognitive_state.get("conversational_trajectory", "opening")
        follow_up = cognitive_state.get("follow_up_focus", "")
        
        prompt += f"\n[COGNITIVE STATE]\nTrajectory: {trajectory}\nMonologue: \"{thought}\"\n"
        prompt += MODE_INSTRUCTIONS.get(mode, MODE_INSTRUCTIONS["casual_chat"]) + "\n"
        
        if follow_up:
            prompt += f"FOCUS: {follow_up}\n"
            
        action_bridge = cognitive_state.get("suggested_action_bridge")
        if action_bridge:
            prompt += f"ACTION BRIDGE: User reached breakthrough. Propose goal: \"{action_bridge.get('suggested_goal_title')}\"\n"
            
        if cognitive_state.get("emotional_intensity") == "high":
            prompt += HIGH_INTENSITY_OVERRIDE + "\n"

    if per_chat_history:
        prompt += f"\n[RECENT CONVERSATION]\n"
        for msg in per_chat_history:
            role = "AI" if msg["role"] == "ai" else "USER"
            prompt += f"{role}: {msg['content']}\n"

    return prompt
