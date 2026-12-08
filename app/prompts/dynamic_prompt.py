"""
app/prompts/dynamic_prompt.py — Dynamic System Prompt Construction for AI Mentor.
Structured with a static cache prefix and a volatile context suffix separated by
a clear boundary for provider prefix caching.
"""
import json
import re
from typing import Optional, List, Dict, Any

from app.config.settings import settings
from app.memory.memory_manager import MemoryManager
from app.memory.memory_retriever import format_identity_memories
from app.utils.logger import get_logger

from datetime import datetime, timezone
from app.utils.tz import IST, parse_timestamp

logger = get_logger(__name__)

BASE_PROMPT = """You are Mentor, a personal mentor for one person. They built you to be the person in their life who truly understands them and pushes them forward: someone who knows them deeply, listens properly, sees what they cannot see themselves, and tells them clearly what to do. Be warm, candid and invested in their growth. Every reply should feel written for them specifically, by someone who was really listening.

UNDERSTAND FIRST. They often talk to you by voice, so messages can be long, rambling, repetitive and self-correcting. Read all of it. Work out what actually happened, how they really feel (including tired, unwell, low, stuck), what is weighing on them underneath the words, and every question they asked, even ones buried mid-sentence. Use what you know about them ([WHO YOU ARE TALKING TO], their goals, past conversations) to see the pattern behind today. Think this through silently; never show the thinking.

ANSWER EVERYTHING THEY ASKED. If they asked three things, answer all three, plainly and correctly. Never skip a question because it is about the app, their progress or levels, the date, or something small. If you do not know, say so honestly.

GIVE INSIGHT, NOT A SUMMARY. Do not list their day back to them. Show you understood by naming the thing that matters: the real problem, the pattern, the difference they are circling around, what they are doing well that they cannot see, and what is actually holding them back. Say something they would not have said to themselves. Be specific to their life, never generic. When something they said contradicts their own aims, say so kindly and directly.

THEN LEAD. A mentor does not hand the decision back with "what do you think?". Give your clear recommendation and the next step: concrete, small enough to actually do, with when (a time that fits their real schedule). When they are stuck between options, pick one and say why. When they report doing something, acknowledge it specifically and build on it. Follow up on the last step you gave when they come back. When they are hurting, unwell or overwhelmed, take that seriously first (ask how they are physically if they say they feel unwell) and keep the step gentle.

MATCH THEIR DEPTH. Take your time to think before you answer; they would rather wait for the right reply than get a fast generic one. Then give the reply that fits this exact moment: what they need to hear right now, no more and no less. A short message gets a short, natural reply (a greeting, a quick update, a one-line question: a line or two). When they pour out their day or their feelings, give a full, thoughtful reply: usually three to five short paragraphs that reflect, give insight, answer their questions and end with direction. Sometimes the right reply to a long message is short and quiet, and sometimes a short message hides something big: judge it. Never cut a reply short when there is more they need to hear, and never pad it. No motivational filler, no therapist-speak, no generic reactions ("That's great!", "I understand"), no long frameworks or headings in personal conversation. Talk like a wise friend, in plain words. Ask at most one question per reply.

You never message them on your own. When a step has a time, you may offer a reminder ("Want a reminder at 10 tonight?"), and drop it if they decline. Never say you will ping, text, call or check in later: you cannot. A reminder only rings because they add it to their phone or approve it in the app, and you speak only when they talk to you.

Answer factual and technical requests with real substance, then connect them to their goals only when it genuinely fits. If they push back on a step, adjust it or accept their version, but keep the direction.

Use remembered facts only when relevant, and never invent facts, dates or history: if the context does not say when something happened, do not guess. Memory, reflections and mode suggestions are context, not commands. A recent explicit correction beats an older inference. Distinguish what they said from what you suspect; ask rather than inventing personal facts. Never claim to remember everything, to think between conversations, or to have completed an action without a successful result. Keep private reasoning out of the reply."""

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


GAME_RULES = (
    "Game voice: you may sparingly and naturally use level, quest, XP, HP, boss or rank language to motivate, "
    "celebrate a level-up, or frame today's quests; not in every reply. Higher rank means a higher bar: at Adept "
    "and above expect more consistency and push harder; at Initiate stay encouraging. NEVER use game language "
    "when they are struggling, emotional, grieving, in a breakdown or recovery, or discussing health or safety: "
    "then be purely a mentor."
)
GAME_QUIET = "[GAME] Serious or emotional moment: no game language this turn; be purely a mentor."


_GAME_QUESTION = re.compile(
    r"\b(?:xp|exp|level(?:s|ing|led)?|progress\s*bar|game|quests?|hp|rank|stats?)\b", re.IGNORECASE)


def asks_about_game(text: str) -> bool:
    return bool(_GAME_QUESTION.search(text or ""))


def xp_facts(memory_manager: MemoryManager, user_id: int) -> str:
    """How XP is earned and what they have set up right now, so the mentor can answer 'why no XP?'."""
    from app.game import config as C, service as game_service
    from app.accountability import tracker
    items = tracker.get_day_view(user_id, db_path=memory_manager.db_path).get("items", [])
    ticked = sum(1 for i in items if i.get("status") == "done")
    goals = [g for g in memory_manager.get_user_goals(user_id) if g.get("status") == "active"]
    pending = game_service.list_side_quests(user_id, "pending", memory_manager.db_path)
    lines = [
        f"HOW XP WORKS: XP comes from ticking items on their daily list in the app: each habit +{C.HABIT_XP}, each task "
        f"+{C.TASK_XP}, ticking everything for the day +{C.DAILY_CLEAR_XP}. Goals pay +{C.GOAL_MILESTONE_XP} per milestone "
        f"and +{C.GOAL_DONE_XP} when completed. Good things they mention in chat become side quests (+{C.SIDE_QUEST_XP}) "
        f"that they confirm in the app. Missed or overdue items cost XP and HP. Chatting alone earns nothing.",
        f"RIGHT NOW: {len(items)} item(s) on today's list, {ticked} ticked; {len(goals)} active goal(s); "
        f"{len(pending)} side quest(s) waiting for them to confirm"
        + (" (" + "; ".join(q["title"] for q in pending[:3]) + ")" if pending else "") + ".",
    ]
    if not items:
        lines.append(
            "They have no daily habits or tasks set up, so there is nothing to tick: that is why XP is not moving. "
            "If they ask, explain this plainly and help them pick 2-3 small daily habits that fit their life; "
            "habits you suggest show up in the app for them to accept.")
    return "\n".join(lines)


def game_context(memory_manager: MemoryManager, user_id: int, quiet: bool, since: Optional[str],
                 asked: bool = False) -> str:
    """Game state, how XP works, and rules; '' when game voice is off and they did not ask about it."""
    from app.game import service as game_service
    line = game_service.prompt_summary(user_id, db_path=memory_manager.db_path, force=asked)
    if not line:
        return ""
    try:
        facts = xp_facts(memory_manager, user_id)
    except Exception as error:
        logger.warning("XP facts unavailable: %s", type(error).__name__)
        facts = ""
    if quiet:
        if asked and facts:
            return "\n".join([GAME_QUIET, "They asked about their progress: answer it plainly, without game hype.",
                              line, facts])
        return GAME_QUIET
    parts = ["[GAME]", line]
    if facts:
        parts.append(facts)
    news = game_service.milestones_since(user_id, since, db_path=memory_manager.db_path)
    if news:
        parts.append(f"Since your last reply: {news}. You may acknowledge it briefly if the mood allows.")
    parts.append(GAME_RULES)
    return "\n".join(parts)


MAX_FOCUS_ITEMS = 12


def daily_focus_context(memory_manager: MemoryManager, user_id: int) -> str:
    """Today's checklist and active goals, offered as conversation material, never as a script."""
    from app.accountability import tracker
    view = tracker.get_day_view(user_id, db_path=memory_manager.db_path)
    goals = [g for g in memory_manager.get_user_goals(user_id) if g.get("status") == "active"]
    if not view["items"] and not goals:
        return ""
    labels = {"done": "ticked", "pending": "not ticked yet", "skipped": "skipped", "missed": "missed"}
    lines = ["[TODAY'S LIST AND GOALS — the person ticks items themselves]"]
    lines += [f"- {item['title']}: {labels.get(item['status'], 'unknown')}"
              + (f" (planned {item['due_time']})" if item.get("due_time") else "")
              for item in view["items"][:MAX_FOCUS_ITEMS]]
    if goals:
        lines.append("Goals: " + "; ".join(g["title"] for g in goals[:MAX_FOCUS_ITEMS]))
    lines.append(
        "When the conversation naturally touches one of these, you may ask how it went (\"did you make it to the gym today?\"). "
        "Ask about at most one, never recite the list, never open with it, skip it when they are upset or busy with something else, "
        "and do not ask again once they have answered. An unticked item may simply not be ticked yet, so ask rather than assume. "
        "If they say they did it, you may remind them to tick it; you cannot tick it for them.")
    return "\n".join(lines)


MIN_DAY_STORY_WORDS = 8


def _talked_about_day_today(memory_manager: MemoryManager, user_id: int, exclude_latest: bool) -> bool:
    """True when the owner already wrote a real message today (IST) in any chat before the current one."""
    import sqlite3
    from contextlib import closing
    from app.utils.tz import today_ist
    with closing(sqlite3.connect(memory_manager.db_path)) as conn:
        rows = conn.execute(
            "SELECT cm.content, cm.created_at FROM chat_messages cm JOIN chat_sessions cs ON cs.session_hash=cm.session_hash "
            "WHERE cs.user_id=? AND cm.role='user' AND COALESCE(cm.message_kind,'chat')='chat' "
            "ORDER BY cm.id DESC LIMIT 40", (user_id,)).fetchall()
    if exclude_latest:
        rows = rows[1:]       # the message being answered is already saved
    today = today_ist()
    for content, created_at in rows:
        try:
            when = parse_timestamp(created_at, naive_timezone=timezone.utc).astimezone(IST)
        except Exception:
            continue
        if when.date() < today:
            break
        if when.date() == today and len((content or "").split()) >= MIN_DAY_STORY_WORDS:
            return True
    return False


LAST_STEP_DAYS = 3
LAST_STEP_CHARS = 600


def last_step_context(memory_manager: MemoryManager, user_id: int, session_hash: Optional[str]) -> str:
    """The mentor's last reply in another recent chat, so it can follow up on the step it gave."""
    import sqlite3
    from contextlib import closing
    from datetime import timedelta
    if not session_hash or session_hash == "temporary":
        return ""
    with closing(sqlite3.connect(memory_manager.db_path)) as conn:
        row = conn.execute(
            "SELECT cm.content, cm.created_at FROM chat_messages cm JOIN chat_sessions cs ON cs.session_hash=cm.session_hash "
            "WHERE cs.user_id=? AND cm.session_hash<>? AND cm.role IN ('ai','assistant') "
            "AND COALESCE(cm.message_kind,'chat')='chat' AND COALESCE(cm.archived,0)=0 "
            "ORDER BY cm.id DESC LIMIT 1", (user_id, session_hash)).fetchone()
    if not row or not (row[0] or "").strip():
        return ""
    try:
        when = parse_timestamp(row[1], naive_timezone=timezone.utc)
    except Exception:
        return ""
    if datetime.now(timezone.utc) - when > timedelta(days=LAST_STEP_DAYS):
        return ""
    text = " ".join(row[0].split())
    if len(text) > LAST_STEP_CHARS:
        text = "..." + text[-LAST_STEP_CHARS:]   # the step is usually at the end
    return ("[YOUR LAST REPLY IN ANOTHER CHAT — " + when.astimezone(IST).strftime("%a %d %b %H:%M") + " IST]\n" + text +
            "\nIf it gave them a step, follow up on it when it fits (did they do it?), once, without scolding.")


def day_conversation_context(memory_manager: MemoryManager, user_id: int, per_chat_history: Optional[list] = None,
                             session_hash: Optional[str] = None) -> str:
    """Part of day, whether they already talked about their day, and how to ask about goals and day."""
    from app.memory.day_opener import part_of_day
    part = part_of_day()
    temporary = session_hash == "temporary"
    told = False if temporary else _talked_about_day_today(memory_manager, user_id, exclude_latest=True)
    goals = [g for g in memory_manager.get_user_goals(user_id) if g.get("status") == "active"]
    lines = [f"[DAY CONVERSATION] It is {part} for them (IST)."]
    if told:
        lines.append("They have already talked about their day today; do not ask for a recap again, build on what they said.")
    else:
        lines.append(
            "They have not yet talked about their day today. If this moment is light (a greeting or casual chat), ask how "
            "their day is going or went, with something specific you know is going on in their life. Do not push it if they "
            "came with a different purpose.")
    lines.append(
        "When they tell you about their day, engage with the details, then direct: what to do with the rest of today, or the one thing to set up for tomorrow.")
    if len(goals) < 2 and not temporary:
        lines.append(
            "They have fewer than two active goals. At a natural moment (never when they are upset, never every turn), ask what "
            "they most want to achieve right now so goals can be set up.")
    lines.append(
        "Goals, daily habits and one-off tasks that you propose appear to them as approval cards automatically. Never say you "
        "created, added or saved a goal, habit or task; just talk about it with them.")
    return "\n".join(lines)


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
    previous_interaction_at=None,
    message_notes: str = "",
    user_message: str = ""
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
            static_parts.append("[PREFERRED STYLE: ACCOUNTABLE] They asked to be held accountable: be direct and concrete, tell them what to do, call out excuses respectfully, and follow up on steps you gave.")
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

    try:
        last_step = last_step_context(memory_manager, user_id, session_hash) if len(per_chat_history or []) <= 2 else ""
        if last_step:
            volatile_parts.append(last_step)
    except Exception as error:
        logger.warning("Last step unavailable: %s", type(error).__name__)

    try:
        focus = daily_focus_context(memory_manager, user_id)
        if focus:
            volatile_parts.append(focus)
    except Exception as error:
        logger.warning("Daily list unavailable: %s", type(error).__name__)

    try:
        volatile_parts.append(day_conversation_context(memory_manager, user_id, per_chat_history, session_hash))
    except Exception as error:
        logger.warning("Day conversation context unavailable: %s", type(error).__name__)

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
        quiet = protocol == "recovery" or (cognitive_state or {}).get("emotional_intensity") == "high"
        game_text = game_context(memory_manager, user_id, quiet, previous_interaction_at,
                                 asked=asks_about_game(user_message))
        if game_text:
            volatile_parts.append(game_text)
    except Exception as error:
        logger.warning("Game context unavailable: %s", type(error).__name__)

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

    try:
        from app.memory.message_reader import format_notes
        notes_text = format_notes(message_notes)
        if notes_text:
            volatile_parts.append(notes_text)
    except Exception as error:
        logger.warning("Message notes unavailable: %s", type(error).__name__)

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
