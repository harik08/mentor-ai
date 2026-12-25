from app.config import offline as _offline  # noqa: F401  (first: keeps model and library files local, no downloads)
from fastapi import FastAPI, HTTPException, status, UploadFile, File, Query, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response
from contextlib import asynccontextmanager
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any, Literal
import uuid
import json
import re
import asyncio
from time import perf_counter
from datetime import datetime

from app.utils.logger import get_logger
from app.memory.memory_manager import MemoryManager
from app.memory.memory_retriever import format_memories_for_prompt
from app.memory.vector_store import VectorMemoryManager
from app.memory import portrait, suggestions
from app.scheduler.summarization_scheduler import start_summarization_scheduler
from app.scheduler.memory_consolidator import start_consolidation_scheduler
from app.scheduler.task_scheduler import start_task_scheduler
from app.scheduler.routine_scheduler import start_routine_scheduler
from app.scheduler.accountability_scheduler import start_accountability_scheduler
from app.services.router import llm_router
from app.services.daily_briefing_service import generate_daily_briefing
from app.prompts.dynamic_prompt import generate_dynamic_prompt
from app.memory import message_reader
from app.utils import chat_time
from app.utils.tz import now_ist_naive
from app.services.cognitive_analyzer import CognitiveAnalyzer, prepare_actions, needs_action_analysis, accepts_reminder_offer
from app.services.groq_service import groq_service
from app.services import voice_service
from app.config.settings import settings
from app.routers.task_router import task_router
from app.routers.routine_router import routine_router
from app.routers.mentor_authority_router import router as mentor_authority_router
from app.routers.life_audit_router import router as life_audit_router
from app.routers.tracker_router import router as tracker_router
from app.routers.game_router import router as game_router
from app.routers.suggestion_router import router as suggestion_router
from app.routers.conversation_router import router as conversation_router
from app.scheduler.vector_index_scheduler import start_vector_index_scheduler
from app.utils.stream_events import stream_event
from app.game import chat_detector
from app.services.auth_service import require_owner, router as auth_router, OWNER_ID
from app.routers.goal_review_router import router as goal_review_router

logger = get_logger(__name__)

# Initialize memory managers globally
memory_manager = MemoryManager()
vector_memory = VectorMemoryManager()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    logger.info("Starting FastAPI application...")
    
    # Start the background summarization scheduler
    summarization_task = start_summarization_scheduler(memory_manager)
    logger.info("Background summarization scheduler started.")
    
    # Start the background memory consolidation scheduler
    consolidation_task = start_consolidation_scheduler(memory_manager)
    logger.info("Background memory consolidation scheduler started.")
    
    # Start proactive task scheduler
    task_scheduler_task = start_task_scheduler(memory_manager)
    logger.info("Background proactive task scheduler started.")
    
    # Start routine scheduler
    routine_scheduler_task = start_routine_scheduler()
    logger.info("Background routine scheduler started.")
    
    # Start accountability scheduler (P9)
    accountability_task = start_accountability_scheduler(memory_manager)
    logger.info("Background accountability scheduler started.")

    vector_index_task = start_vector_index_scheduler(memory_manager, vector_memory)
    # Load the local embedding model now, in the background, so the first message does not wait for it.
    asyncio.get_running_loop().run_in_executor(None, vector_memory._ensure_initialized)
    if voice_service.local_voice_enabled():
        voice_service.warm_in_background()

    yield  # The app is running
    
    # Shutdown actions
    logger.info("Shutting down FastAPI application...")
    
    # Cancel background schedulers
    summarization_task.cancel()
    consolidation_task.cancel()
    task_scheduler_task.cancel()
    routine_scheduler_task.cancel()
    accountability_task.cancel()
    vector_index_task.cancel()
    await asyncio.gather(summarization_task, consolidation_task, task_scheduler_task, routine_scheduler_task,
                         accountability_task, vector_index_task,
                         return_exceptions=True)
    logger.info("Background schedulers stopped.")

# Initialize FastAPI app with the lifespan context manager
app = FastAPI(
    title="AI Mentor Backend",
    description="REST Backend system for the personal AI mentor React Web Chat",
    lifespan=lifespan, dependencies=[Depends(require_owner)],
    docs_url=None, redoc_url=None, openapi_url=None
)

allowed_origins = [
    "http://localhost:5173", "https://localhost:5173",
    "http://127.0.0.1:5173", "https://127.0.0.1:5173",
    "http://localhost:3000", "https://localhost:3000",
    "http://127.0.0.1:3000", "https://127.0.0.1:3000",
    "http://localhost:4173", "https://localhost:4173",
    "http://127.0.0.1:4173", "https://127.0.0.1:4173",
]
extra_origins = getattr(settings, "EXTRA_CORS_ORIGINS", "")
if extra_origins:
    allowed_origins += [o.strip() for o in extra_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware('http')
async def private_response_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store, no-transform'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
    return response

app.include_router(task_router)
app.include_router(routine_router)
app.include_router(mentor_authority_router)
app.include_router(life_audit_router)
app.include_router(tracker_router)
app.include_router(game_router)
app.include_router(suggestion_router)
app.include_router(conversation_router)
app.include_router(auth_router)
app.include_router(goal_review_router)


# --- Request/Response Schemas ---

class SessionCreateRequest(BaseModel):
    user_id: int = 12345
    title: Optional[str] = None

class SessionRenameRequest(BaseModel):
    title: str

class SwitchSessionRequest(BaseModel):
    user_id: int = 12345
    session_hash: str

class ChatStreamRequest(BaseModel):
    event_stream: bool = False
    retry: bool = False
    turn_id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=1, max_length=128)
    user_id: int = 12345
    session_hash: str
    message: str = Field(..., min_length=1, max_length=64000)
    chat_history: Optional[List[Dict[str, str]]] = None # For temporary/client-side history context
    web_search: Optional[bool] = False
    deep_search: Optional[bool] = False
    opener: Optional[str] = Field(default=None, max_length=500)

    @field_validator('chat_history')
    @classmethod
    def validate_temporary_history(cls, history):
        if history is None:
            return history
        if len(history) > 100 or sum(len(item.get('content', '')) for item in history) > 128000:
            raise ValueError('Temporary history is too large. Start a new temporary chat.')
        if any(item.get('role') not in ('user', 'assistant', 'ai') or 'content' not in item for item in history):
            raise ValueError('History must contain user or assistant messages with content.')
        return history

class ResearchExecuteRequest(BaseModel):
    event_stream: bool = False
    turn_id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=1, max_length=128)
    user_id: int = 12345
    session_hash: str
    query: str = Field(min_length=1, max_length=64000)
    plan: Dict[str, Any]

class FeedbackRequest(BaseModel):
    user_id: int = 12345
    session_hash: str
    user_message: str
    ai_response: str
    rating: str  # "thumbs_up" or "thumbs_down"

class MemoryCreateRequest(BaseModel):
    user_id: int = 12345
    category: Literal['stable', 'dynamic', 'pattern'] = 'stable'
    content: str = Field(min_length=1, max_length=16000)
    confidence: Optional[float] = Field(default=1.0, ge=0, le=1)

class MemoryUpdateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=16000)
    confidence: Optional[float] = Field(default=None, ge=0, le=1)

class MetaUpdateRequest(BaseModel):
    meta_prompt: str

class GoalCreateRequest(BaseModel):
    user_id: int = 12345
    title: str
    category: str
    due_date: Optional[str] = ""
    checklist: Optional[List[Dict[str, Any]]] = None
    timeline: str = "short-term"
    why: Optional[str] = ""

GOAL_STATUSES = ("active", "paused", "completed", "archived")

class GoalUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    status: Optional[Literal["active", "paused", "completed", "archived"]] = None
    progress: Optional[float] = None
    checklist: Optional[List[Dict[str, Any]]] = None
    due_date: Optional[str] = Field(default=None, max_length=10)
    category: Optional[str] = Field(default=None, max_length=80)
    why: Optional[str] = Field(default=None, max_length=500)

# --- REST Endpoints ---

@app.get("/")
async def root():
    return {
        "status": "AI Mentor Backend is running"
    }

@app.get("/health")
async def health_check():
    return {"status": "ok"}
@app.get("/api/sessions")
async def get_sessions(user_id: int = 12345):
    """Retrieves all chat sessions for the user."""
    try:
        memory_manager.clean_empty_sessions(user_id)
        sessions = memory_manager.get_user_sessions(user_id)
        # Ensure at least one session is active/created if list is empty
        if not sessions:
            memory_manager.get_current_session(user_id)
            sessions = memory_manager.get_user_sessions(user_id)
        return {"sessions": sessions}
    except Exception as e:
        logger.error(f"Error fetching sessions: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.post("/api/sessions")
async def create_session(req: SessionCreateRequest):
    """Creates a new session and returns it."""
    try:
        new_session_hash = str(uuid.uuid4())
        title = req.title or f"Chat {datetime.now().strftime('%m/%d %H:%M')}"
        memory_manager.set_current_session(req.user_id, new_session_hash, title)
        
        # Retrieve the updated session list to return the newly created session item
        sessions = memory_manager.get_user_sessions(req.user_id)
        new_session = next((s for s in sessions if s["session_hash"] == new_session_hash), None)
        
        return {"status": "ok", "session": new_session}
    except Exception as e:
        logger.error(f"Error creating session: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.post("/api/sessions/switch")
async def switch_session(req: SwitchSessionRequest):
    """Switches the active session to the provided session_hash."""
    try:
        sessions = memory_manager.get_user_sessions(req.user_id)
        session = next((s for s in sessions if s["session_hash"] == req.session_hash), None)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        
        memory_manager.set_current_session(req.user_id, req.session_hash, session["title"])
        return {"status": "ok", "current_session": session}
    except Exception as e:
        logger.error(f"Error switching session: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.get("/api/sessions/{session_hash}/history")
async def get_history(session_hash: str, before_id: Optional[int] = Query(default=None, gt=0), limit: int = Query(default=100, ge=1, le=200)):
    """Retrieves conversation history for a specific session."""
    try:
        if session_hash == "temporary":
            return {"history": [], "has_more": False, "next_before_id": None}
            
        history = memory_manager.get_session_history(session_hash, limit=limit + 1, include_archived=True, before_id=before_id)
        has_more = len(history) > limit
        history = history[-limit:]
        return {"history": history, "has_more": has_more, "next_before_id": history[0]["id"] if has_more else None}
    except Exception as e:
        logger.error(f"Error fetching history: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.post("/api/sessions/{session_hash}/rename")
async def rename_session(session_hash: str, req: SessionRenameRequest):
    """Renames a session. Only sets manually_named = 1 if the title actually changes."""
    try:
        # Check current title to prevent accidental manual-lock on unchanged rename
        current_session = memory_manager.get_session_by_hash(session_hash)
        current_title = current_session.get("title", "") if current_session else ""
        new_title = req.title.strip()
        
        if not new_title or new_title == current_title:
            # No change — don't lock manual naming
            return {"status": "ok", "title": current_title}
        
        memory_manager.rename_session(session_hash, new_title)
        return {"status": "ok", "title": new_title}
    except Exception as e:
        logger.error(f"Error renaming session {session_hash}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.get("/api/profile/focus")
async def get_focus_profile(user_id: int = 12345):
    """Retrieves focus profile merged with machine-derived metrics and sufficiency flags (P12)."""
    try:
        profile = memory_manager.get_focus_profile(user_id)
        return {"status": "ok", "profile": profile}
    except Exception as e:
        logger.error(f"Error fetching focus profile for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.delete("/api/sessions/{session_hash}")
async def delete_session(session_hash: str):
    """Deletes the chat session, SQLite history, summaries, and ChromaDB vector memories."""
    try:
        if session_hash.startswith('main_chat_'):
            raise HTTPException(409, 'The main chat cannot be deleted.')
        active = _active_streams.pop(session_hash, None)
        if active:
            active[1].cancel()
        # SQLite is authoritative: late index writes/retrieval cannot revive a deleted session.
        await asyncio.to_thread(memory_manager.delete_session, session_hash)
        await asyncio.to_thread(vector_memory.delete_session_interactions, session_hash)
        
        return {"status": "ok", "deleted_session": session_hash}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting session {session_hash}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

class MessageStatusUpdateRequest(BaseModel):
    session_hash: Optional[str] = None
    message_id: Optional[int] = None
    turn_id: Optional[str] = None
    message_index: Optional[int] = None
    task_status: Optional[str] = None
    action_bridge_status: Optional[str] = None

@app.get("/api/messages/{message_id}")
async def get_message(message_id: int):
    """Retrieves a single message by ID with metadata."""
    msg = memory_manager.get_message_by_id(message_id)
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    return msg

@app.put("/api/messages/status")
async def update_message_status(req: MessageStatusUpdateRequest):
    """Updates task_status or action_bridge status for a message in database by message_id or fallback message_index."""
    try:
        updated = False
        if req.message_id is not None:
            updated = memory_manager.update_message_status(
                req.message_id, req.task_status, req.action_bridge_status
            )
        elif req.session_hash and req.turn_id:
            updated = memory_manager.update_message_status_by_turn(
                req.session_hash, req.turn_id, req.task_status, req.action_bridge_status
            )
        elif req.session_hash and req.message_index is not None:
            updated = memory_manager.update_message_status_by_index(
                req.session_hash, req.message_index, req.task_status, req.action_bridge_status
            )
        
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found or status update failed")
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating message status: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")



# ponytail: one API worker owns live tasks; shared cancellation is needed for multiple workers.
_active_streams: dict[str, tuple[str, asyncio.Task]] = {}


def _claim_stream(session_hash: str, turn_id: str):
    if session_hash in _active_streams:
        raise HTTPException(status_code=409, detail="A response is already generating for this session.")
    _active_streams[session_hash] = (turn_id, asyncio.current_task())


def _release_stream(session_hash: str, turn_id: str):
    if _active_streams.get(session_hash, (None,))[0] == turn_id:
        _active_streams.pop(session_hash, None)


class UndoTurnRequest(BaseModel):
    turn_id: str = Field(min_length=1, max_length=128)


@app.post("/api/sessions/{session_hash}/revert")
async def undo_turn(session_hash: str, req: UndoTurnRequest):
    try:
        await asyncio.to_thread(memory_manager.undo_chat_turn, session_hash, req.turn_id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    active = _active_streams.get(session_hash)
    if active and active[0] == req.turn_id:
        active[1].cancel()
        _release_stream(session_hash, req.turn_id)
    await asyncio.to_thread(vector_memory.delete_turn_interactions, req.turn_id)
    await asyncio.to_thread(chat_detector.undo_turn, req.turn_id, memory_manager.db_path)
    await asyncio.to_thread(suggestions.undo_turn, req.turn_id, memory_manager.db_path)
    return {"status": "undone", "turn_id": req.turn_id}


@app.post("/api/chat/stream")
async def chat_stream(req: ChatStreamRequest):
    started = perf_counter()
    try:
        async with asyncio.timeout(None if req.deep_search else settings.CHAT_STARTUP_TIMEOUT_SECONDS):
            return await _prepare_chat_stream(req, started)
    except TimeoutError:
        raise HTTPException(status_code=504, detail="The mentor did not start replying in time. Please retry.") from None


async def _prepare_chat_stream(req: ChatStreamRequest, request_started: float):
    """Handles an incoming chat message, processes memories/monologue, and streams the reply."""
    _claim_stream(req.session_hash, req.turn_id)
    try:
        is_temporary = req.session_hash == "temporary"
        if not await asyncio.to_thread(memory_manager.start_chat_turn, req.session_hash, req.turn_id, retry_message=req.message if req.retry else None):
            raise HTTPException(status_code=409, detail="This turn was already started or undone.")
        
        from app.accountability import store as accountability_store
        previous_interaction_at = None if is_temporary else await asyncio.to_thread(accountability_store.get_last_user_message_at, req.user_id, db_path=memory_manager.db_path, exclude_turn_id=req.turn_id)

        # 1. Save user message to database (if not temporary)
        if not is_temporary:
            opener_text = (req.opener or "").strip()
            if opener_text and not req.retry and not await asyncio.to_thread(memory_manager.get_chat_message_count, req.session_hash):
                # The day opener the owner is answering becomes the mentor's first message in this chat.
                await asyncio.to_thread(memory_manager.add_chat_message, req.session_hash, "ai", opener_text)
            await asyncio.to_thread(memory_manager.add_chat_message, req.session_hash, "user", req.message, turn_id=req.turn_id)
            if not req.retry:
                await asyncio.to_thread(memory_manager.increment_interaction, req.user_id)
        
        # INTERCEPT: If Deep Search is enabled, generate a Research Plan instead of normal chat
        if req.deep_search:
            from app.services.research_service import generate_research_plan
            plan = await generate_research_plan(req.message)
            if not await asyncio.to_thread(memory_manager.finish_chat_turn, req.session_hash, req.turn_id, planned=True):
                raise HTTPException(status_code=409, detail="This turn was undone.")
            async def plan_generator():
                if _active_streams.get(req.session_hash, (None,))[0] != req.turn_id:
                    return
                _active_streams[req.session_hash] = (req.turn_id, asyncio.current_task())
                try:
                    yield stream_event(req.event_stream, 'plan', plan)
                finally:
                    _release_stream(req.session_hash, req.turn_id)
            return StreamingResponse(
                plan_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache, no-transform",
                    "Connection": "keep-alive",
                    "Content-Encoding": "identity",
                    "X-Accel-Buffering": "no", "X-Mentor-Stream": "events" if req.event_stream else "legacy"
                }
            )
        
        # 2. Retrieve structured memories (profile style/adaptive notes)
        memory_context = await asyncio.to_thread(
            format_memories_for_prompt, req.user_id, memory_manager, include_identity=False
        )
        
        semantic_history = ""
        
        # 4. Fetch per-chat history (token-aware selection for persistent chats)
        if is_temporary:
            chat_history = req.chat_history or []
        else:
            chat_history = await asyncio.to_thread(
                memory_manager.select_history,
                req.session_hash,
                token_budget=getattr(settings, "HISTORY_TOKEN_BUDGET", 6000),
                exclude_turn_id=req.turn_id
            )
            recent_ids = [message['id'] for message in chat_history]
            # Avoid sending the current message twice in LLM history
            if chat_history and chat_history[-1].get("role") == "user" and chat_history[-1].get("content") == req.message:
                chat_history = chat_history[:-1]

        async def load_related_context():
            if is_temporary:
                return ""
            context = await asyncio.to_thread(memory_manager.get_relevant_history, req.user_id, req.message, recent_ids)
            if not context:
                context = await asyncio.to_thread(vector_memory.retrieve_relevant_context, req.user_id, req.message, exclude_ids=recent_ids, db_path=memory_manager.db_path)
            return context

        async def load_web_context():
            if not req.web_search:
                return ""
            from app.services.search_service import perform_web_search
            return await perform_web_search(req.message)

        # 4.5 Accountability State Packet & Temporal Summary
        state_packet = ""
        temporal_summary = ""
        if getattr(settings, "ACC_ENABLED", True) and not is_temporary:
            try:
                from app.accountability.engine import compute_state
                from app.accountability.context_packet import build_state_packet
                from app.accountability import store
                from app.utils.temporal_context import get_temporal_summary
                
                if settings.ACC_PACKET_IN_PROMPT:
                    acc_state = await asyncio.to_thread(compute_state, req.user_id, db_path=memory_manager.db_path, previous_interaction_at=previous_interaction_at or '')
                    state_packet = await asyncio.to_thread(build_state_packet, req.user_id, acc_state, max_tokens=settings.STATE_PACKET_TOKEN_BUDGET, query=req.message)
                
                temporal_summary = await asyncio.to_thread(get_temporal_summary, req.user_id, last_message_time=previous_interaction_at, db_path=memory_manager.db_path)
            except Exception as acc_err:
                logger.error(f"Failed to build accountability state packet: {acc_err}")

        # The analysis call only runs when the message mentions a reminder/goal/rule;
        # ordinary conversation goes straight to the reply to cut first-word latency.
        offer_accepted = accepts_reminder_offer(req.message, chat_history)

        # Game: look for a breakdown / side quest while the reply is generated (user turns only;
        # not temporary chats or retries, which would double count).
        game_task = None if (is_temporary or req.retry) else chat_detector.start_for_turn(
            req.user_id, req.turn_id, req.message, memory_manager.db_path)

        suggestion_task = None if (is_temporary or req.retry) else suggestions.start_for_turn(
            req.user_id, req.turn_id, req.session_hash, req.message, chat_history, memory_manager.db_path)

        async def load_analysis():
            if not (needs_action_analysis(req.message) or offer_accepted):
                return CognitiveAnalyzer.conversation_state()
            return await CognitiveAnalyzer.analyze_state(req.message, chat_time.stamp_history(chat_history), temporal_context=temporal_summary)

        async def load_read():
            # Long messages (usually voice notes) get a careful read-through before the reply.
            if not message_reader.needs_read(req.message):
                return ""
            try:
                from app.memory.portrait import format_portrait_for_prompt
                portrait_text = await asyncio.to_thread(format_portrait_for_prompt, memory_manager.db_path, req.user_id)
            except Exception:
                portrait_text = ""
            last_reply = next((m.get("content", "") for m in reversed(chat_history or [])
                               if m.get("role") in ("ai", "assistant")), "")
            now = now_ist_naive()
            time_context = "\n".join(filter(None, [
                f"TIME NOW: {chat_time.clock(now)} IST.", chat_time.today_line(now),
                chat_time.gap_note(previous_interaction_at, now)]))
            return await message_reader.read_message(req.message, portrait_text, last_reply, time_context)

        cognitive_state, semantic_history, web_search_context, message_notes = await asyncio.gather(
            load_analysis(), load_related_context(), load_web_context(), load_read()
        )
        logger.info("Analysis and related context prepared")

        # Validate proposals independently of the analyzer's self-reported intent/results.
        prepare_actions(cognitive_state, req.message, accepted_offer=req.message if offer_accepted else "")
        extracted_task = cognitive_state.get("extracted_task")
        extracted_directive = cognitive_state.get("extracted_directive")
        suggested_bridge = cognitive_state.get("suggested_action_bridge")
        
        if extracted_directive and not is_temporary:
            directive_text = extracted_directive.get("directive")
            if directive_text:
                directive = memory_manager.create_mentor_directive(req.user_id, directive_text)
                extracted_directive["auto_executed"] = bool(directive and directive.get("id", 0) > 0)
                if not extracted_directive["auto_executed"]:
                    extracted_directive["execution_error"] = "The rule could not be saved."
                
        if extracted_task and not is_temporary:
            logger.info('Reminder proposed; explicit execution=%s', extracted_task.get('auto_execute'))
            if extracted_task.get("auto_execute"):
                try:
                    from app.services.task_service import TaskService
                    task_svc = TaskService(memory_manager.db_path)
                    saved_task = task_svc.create_reminder(
                        user_id=req.user_id,
                        title=extracted_task.get("title", "Reminder"),
                        schedule_time=extracted_task.get("schedule_time", ""),
                        description=extracted_task.get("description", ""),
                        cron_expression=extracted_task.get("cron_expression", ""),
                        action_key=f"turn:{req.turn_id}:task"
                    )
                    t_id = saved_task.get('task_id', saved_task.get('commitment_id'))
                    if not isinstance(t_id, int) or t_id <= 0:
                        raise RuntimeError("Reminder write returned no valid ID")
                    extracted_task.update(saved_task)
                    extracted_task["auto_executed"] = True
                    logger.info(f"Auto-created scheduled task ID: {t_id}")
                except Exception as task_err:
                    logger.error(f"Failed to auto-execute task creation: {task_err}")
                    extracted_task["execution_error"] = str(task_err) if isinstance(task_err, ValueError) else "The reminder could not be saved. Try approving it again."

        if suggested_bridge and not is_temporary:
            logger.info('Goal proposed; explicit execution=%s', suggested_bridge.get('auto_execute'))
            if suggested_bridge.get("auto_execute"):
                try:
                    g_id = memory_manager.add_user_goal(
                        user_id=req.user_id,
                        title=suggested_bridge.get("suggested_goal_title", "Focus Goal"),
                        category=suggested_bridge.get("category", "General"),
                        progress=0.0,
                        timeline=suggested_bridge.get("timeline", "short-term")
                    )
                    if not isinstance(g_id, int) or g_id <= 0:
                        raise RuntimeError("Goal write returned no valid ID")
                    suggested_bridge["goal_id"] = g_id
                    suggested_bridge["auto_executed"] = True
                    suggested_bridge["status"] = "added"
                    logger.info(f"Auto-created goal ID: {g_id}")
                except Exception as goal_err:
                    logger.error(f"Failed to auto-execute goal creation: {goal_err}")
                    suggested_bridge["execution_error"] = "The goal could not be saved. Try approving it again."
        
        # 6. Generate system prompt
        routine_instruction = ""
        if not is_temporary:
            routine_id = memory_manager.get_session_routine_id(req.session_hash)
            if routine_id:
                routine = memory_manager.get_user_routine(routine_id)
                if routine and routine.get("is_enabled", 1) == 1:
                    routine_instruction = routine.get("system_instruction", "")

        full_prompt = await asyncio.to_thread(generate_dynamic_prompt,
            user_id=req.user_id,
            memory_manager=memory_manager,
            memory_context=memory_context,
            semantic_history=semantic_history,
            per_chat_history=chat_history,
            cognitive_state=cognitive_state,
            session_hash=req.session_hash,
            web_search_context=web_search_context,
            routine_instruction=routine_instruction,
            state_packet=state_packet,
            temporal_context=temporal_summary, previous_interaction_at=previous_interaction_at,
            message_notes=message_notes, user_message=req.message
        )

        # The model sees when each message was sent; what is stored and shown stays exactly as written.
        timed_history = chat_history if is_temporary else chat_time.stamp_history(chat_history)
        timed_message = req.message if is_temporary else chat_time.stamp_latest(req.message, chat_history)

        # 6.5 Token Attribution Logging (§9 guardrail 3)
        try:
            from app.utils.tokens import count_tokens
            if "=== VOLATILE CONTEXT" in full_prompt:
                p_parts = full_prompt.split("=== VOLATILE CONTEXT", 1)
                static_t = p_parts[0]
                volatile_t = "=== VOLATILE CONTEXT" + p_parts[1]
            else:
                static_t = full_prompt
                volatile_t = ""
                
            id_tok = count_tokens(static_t)
            pkt_tok = count_tokens(state_packet)
            sem_tok = count_tokens(semantic_history)
            hist_tok = sum(count_tokens(m.get("content", "")) for m in chat_history)
            vol_tok = count_tokens(volatile_t)
            tot_tok = count_tokens(full_prompt) + hist_tok + count_tokens(req.message)
            logger.info(f"prompt tokens: identity={id_tok} packet={pkt_tok} semantic={sem_tok} history={hist_tok} volatile={vol_tok} total={tot_tok}")
        except Exception as tok_log_err:
            logger.debug(f"Token logging error: {tok_log_err}")
        
        logger.info("Chat preparation_ms=%.0f", (perf_counter() - request_started) * 1000)

        async def event_generator():
            if _active_streams.get(req.session_hash, (None,))[0] != req.turn_id:
                return
            _active_streams[req.session_hash] = (req.turn_id, asyncio.current_task())
            try:
                accumulated_response = []
                
                # Send a status label; the model's private analysis stays internal.
                yield stream_event(req.event_stream, 'thought', 'Thinking it through…')
                    
                # Send the task proposal if exists
                if extracted_task and not is_temporary:
                    yield stream_event(req.event_stream, 'task', extracted_task)
                    
                # Send the action bridge proposal if exists
                if suggested_bridge and not is_temporary:
                    yield stream_event(req.event_stream, 'action', suggested_bridge)
                    
                yield stream_event(req.event_stream, 'ready')
                    
                try:
                    response_models = [m.strip() for m in settings.RESPONSE_FALLBACK_MODELS.split(",") if m.strip()]
                    # Stream the content chunks
                    remaining = settings.CHAT_STARTUP_TIMEOUT_SECONDS - (perf_counter() - request_started)
                    if remaining <= 0:
                        raise TimeoutError()
                    async with asyncio.timeout(remaining) as startup:
                        first_content = False
                        async for chunk in llm_router.get_response_stream(
                            user_message=timed_message,
                            system_prompt=full_prompt,
                            chat_history=timed_history,
                            override_models=response_models,
                            # Think inside the reply: models that support it reason before answering.
                            reasoning_effort=settings.REASONING_EFFORT or None
                        ):
                            if _active_streams.get(req.session_hash, (None,))[0] != req.turn_id:
                                return
                            if chunk and chunk.strip() and not first_content:
                                startup.reschedule(None)
                                first_content = True
                                logger.info("Chat first_content_ms=%.0f", (perf_counter() - request_started) * 1000)
                            accumulated_response.append(chunk)
                            yield stream_event(req.event_stream, 'token', chunk)
                        if not first_content:
                            raise RuntimeError("The model returned no answer text")
                except TimeoutError:
                    if ''.join(accumulated_response).strip():
                        yield stream_event(req.event_stream, 'error', {"code": "stream_failed", "message": "The reply was interrupted and has not been saved. Please retry."})
                        return
                    else:
                        yield stream_event(req.event_stream, 'error', {"code": "startup_timeout", "message": "The mentor did not start replying in time. Please retry."})
                        return
                except Exception as stream_err:
                    logger.error("Streaming failed: %s", type(stream_err).__name__)
                    if not ''.join(accumulated_response).strip():
                        yield stream_event(req.event_stream, 'error', {"code": "startup_failed", "message": "The mentor could not start a reply. Please retry."})
                        return
                    yield stream_event(req.event_stream, 'error', {"code": "stream_failed", "message": "The reply was interrupted and has not been saved. Please retry."})
                    return
                
                # Save the final compiled AI response with metadata (skip for temporary)
                full_reply = "".join(accumulated_response)
                if full_reply and not is_temporary:
                    try:
                        # Legacy model tags are text, never authority to update saved items.
                        clean_reply = full_reply
                        final_action_bridge = suggested_bridge
                        confirm_matches = re.findall(r'\[CONFIRM_DONE\](.*?)\[/CONFIRM_DONE\]', full_reply, re.DOTALL)
                        if confirm_matches:
                            clean_reply = re.sub(r'\s*\[CONFIRM_DONE\].*?\[/CONFIRM_DONE\]\s*', ' ', full_reply, flags=re.DOTALL).strip()


                        task_prop_json = json.dumps(extracted_task) if extracted_task else None
                        task_stat = ("scheduled" if extracted_task.get("auto_executed") else "pending") if extracted_task else None
                        action_br_json = json.dumps(final_action_bridge) if final_action_bridge else None
                        
                        saved = await asyncio.to_thread(
                            memory_manager.complete_chat_turn,
                            req.session_hash, req.turn_id, req.user_id, clean_reply,
                            task_proposal=task_prop_json, task_status=task_stat, action_bridge=action_br_json
                        )
                        if not saved:
                            return
                        logger.info("Reply saved; derived indexing queued for turn %s", req.turn_id)
                    except Exception:
                        logger.exception("Reply persistence failed")
                        yield stream_event(req.event_stream, 'error', {"code": "persistence_failed", "message": "The reply could not be saved. Please copy it or retry before leaving this chat."})
                        return
                elif not await asyncio.to_thread(memory_manager.finish_chat_turn, req.session_hash, req.turn_id):
                    return
                if game_task is not None and req.event_stream:
                    found = await chat_detector.collect(game_task)
                    if found and (found["breakdown_id"] or found["side_quest_id"]):
                        yield stream_event(True, 'game', {"breakdown_logged": bool(found["breakdown_id"]),
                                                          "side_quest_id": found["side_quest_id"],
                                                          "side_quest_title": found["side_quest_title"]})
                if suggestion_task is not None and req.event_stream:
                    proposed = await suggestions.collect(suggestion_task)
                    if proposed:
                        yield stream_event(True, 'suggestions', {"suggestions": proposed})
                yield stream_event(req.event_stream, 'done')
                if full_reply and not is_temporary:
                    from app.scheduler.summarization_scheduler import check_and_summarize_active_session
                    asyncio.create_task(check_and_summarize_active_session(req.user_id, req.session_hash, memory_manager))
                    portrait.learn_in_background(memory_manager.db_path, req.user_id)
            finally:
                logger.info("Chat stream_closed_ms=%.0f", (perf_counter() - request_started) * 1000)
                _release_stream(req.session_hash, req.turn_id)
                    
        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "Content-Encoding": "identity",
                "X-Accel-Buffering": "no", "X-Mentor-Stream": "events" if req.event_stream else "legacy"
            }
        )
        
    except (HTTPException, asyncio.CancelledError):
        _release_stream(req.session_hash, req.turn_id)
        raise
    except Exception as e:
        _release_stream(req.session_hash, req.turn_id)
        logger.error(f"Error starting chat stream: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


# --- Deep Research Execution Endpoint ---

@app.post("/api/chat/research_execute")
async def execute_deep_research(req: ResearchExecuteRequest):
    """Executes a previously approved deep research plan and streams the synthesized result."""
    _claim_stream(req.session_hash, req.turn_id)
    try:
        from app.services.research_service import execute_research_stream
        prior_status = await asyncio.to_thread(memory_manager.get_chat_turn_status, req.session_hash, req.turn_id)
        if not await asyncio.to_thread(memory_manager.start_chat_turn, req.session_hash, req.turn_id, resume=True):
            raise HTTPException(status_code=409, detail="This research turn was already started or undone.")
        if prior_status is None and req.session_hash != "temporary":
            await asyncio.to_thread(memory_manager.add_chat_message, req.session_hash, "user", req.query, turn_id=req.turn_id)
        
        async def research_generator():
            if _active_streams.get(req.session_hash, (None,))[0] != req.turn_id:
                return
            _active_streams[req.session_hash] = (req.turn_id, asyncio.current_task())
            try:
                accumulated_response = []
                yield stream_event(req.event_stream, 'thought', 'Executing deep research plan…')
                yield stream_event(req.event_stream, 'ready')
                try:
                    async for chunk in execute_research_stream(req.query, req.plan):
                        if _active_streams.get(req.session_hash, (None,))[0] != req.turn_id:
                            return
                        accumulated_response.append(chunk)
                        yield stream_event(req.event_stream, 'token', chunk)
                except Exception as stream_err:
                    logger.error("Research failed: %s", type(stream_err).__name__)
                    yield stream_event(req.event_stream, 'error', {"code": "stream_failed", "message": "Research was interrupted and has not been saved. Please retry."})
                    return
                full_reply = "".join(accumulated_response)
                if full_reply and req.session_hash != "temporary":
                    try:
                        saved = await asyncio.to_thread(memory_manager.complete_chat_turn, req.session_hash, req.turn_id, req.user_id, full_reply)
                    except Exception:
                        logger.exception("Research reply persistence failed")
                        yield stream_event(req.event_stream, 'error', {"code": "persistence_failed", "message": "The research reply could not be saved. Please copy it before leaving this chat."})
                        return
                else:
                    saved = await asyncio.to_thread(memory_manager.finish_chat_turn, req.session_hash, req.turn_id)
                if saved:
                    yield stream_event(req.event_stream, 'done')
            finally:
                _release_stream(req.session_hash, req.turn_id)

        return StreamingResponse(
            research_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "Content-Encoding": "identity",
                "X-Accel-Buffering": "no", "X-Mentor-Stream": "events" if req.event_stream else "legacy"
            }
        )
    except (HTTPException, asyncio.CancelledError):
        _release_stream(req.session_hash, req.turn_id)
        raise
    except Exception as e:
        _release_stream(req.session_hash, req.turn_id)
        logger.error(f"Error starting deep research stream: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

# --- Feedback Endpoints ---

@app.post("/api/feedback")
async def submit_feedback(req: FeedbackRequest):
    """Saves a thumbs up/down feedback rating for an AI response."""
    try:
        if req.rating not in ("thumbs_up", "thumbs_down"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rating must be 'thumbs_up' or 'thumbs_down'")
        memory_manager.save_feedback(req.user_id, req.session_hash, req.user_message, req.ai_response, req.rating)
        portrait.learn_in_background(memory_manager.db_path, req.user_id)
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving feedback: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.get("/api/feedback/stats")
async def get_feedback_stats(user_id: int = 12345):
    """Returns feedback statistics for the user."""
    try:
        stats = memory_manager.get_feedback_stats(user_id)
        return stats
    except Exception as e:
        logger.error(f"Error fetching feedback stats: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

# --- Memory Management Endpoints ---

class MemoryRestoreRequest(BaseModel):
    snapshot_id: int = Field(gt=0)
    version: str = Field(min_length=64, max_length=64)

@app.get('/api/memory-snapshots')
async def memory_snapshots():
    return await asyncio.to_thread(memory_manager.get_memory_snapshots, 12345)

@app.post('/api/memory-snapshots/restore')
async def restore_memory(req: MemoryRestoreRequest):
    try:
        await asyncio.to_thread(memory_manager.restore_memory_snapshot, 12345, req.snapshot_id, req.version)
        return {'status': 'ok'}
    except ValueError as error:
        raise HTTPException(409, str(error))
    except LookupError as error:
        raise HTTPException(404, str(error))

@app.get("/api/memories")
async def get_memories(user_id: int = 12345):
    """Retrieves all structured memories and adaptive style notes for the user."""
    try:
        memories = memory_manager.get_user_memories(user_id)
        profile = memory_manager.get_user_profile(user_id)
        return {
            "memories": memories,
            "meta_prompt": profile.get("meta_prompt", ""),
            "interaction_count": profile.get("interaction_count", 0)
        }
    except Exception as e:
        logger.error(f"Error fetching memories: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.post("/api/memories")
async def create_memory(req: MemoryCreateRequest):
    """Creates a new structured memory item for the user."""
    try:
        memory_id = memory_manager.add_single_memory(req.user_id, req.category, req.content, req.confidence if req.confidence is not None else 1.0)
        return {"status": "ok", "memory_id": memory_id}
    except ValueError as error:
        raise HTTPException(422, str(error))
    except Exception as e:
        logger.error(f"Error creating memory: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: int):
    """Deletes a specific memory item by ID."""
    try:
        memory_manager.delete_memory(memory_id)
        return {"status": "ok", "deleted_id": memory_id}
    except LookupError as error:
        raise HTTPException(404, str(error))
    except Exception as e:
        logger.error(f"Error deleting memory {memory_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.put("/api/memories/{memory_id}")
async def update_memory(memory_id: int, req: MemoryUpdateRequest):
    """Updates a specific memory item's content and optionally confidence."""
    try:
        memory_manager.update_memory(memory_id, req.content, req.confidence)
        return {"status": "ok", "updated_id": memory_id}
    except LookupError as error:
        raise HTTPException(404, str(error))
    except ValueError as error:
        raise HTTPException(422, str(error))
    except Exception as e:
        logger.error(f"Error updating memory {memory_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

class PortraitUpdateRequest(BaseModel):
    portrait: Dict[str, List[str]]


@app.get("/api/portrait")
async def read_portrait():
    """What the mentor has learned about the owner, section by section."""
    return await asyncio.to_thread(portrait.get_portrait, memory_manager.db_path, 12345)


@app.put("/api/portrait")
async def update_portrait(req: PortraitUpdateRequest):
    """Owner edits replace the portrait; learning continues from it."""
    saved = await asyncio.to_thread(portrait.save_portrait, memory_manager.db_path, 12345, req.portrait)
    return {"status": "ok", "portrait": saved}


@app.post("/api/portrait/learn")
async def learn_portrait_now():
    """Learn from anything new right away (also happens after every reply)."""
    updated = await portrait.learn(memory_manager.db_path, 12345)
    return {"status": "ok", "updated": updated}


@app.put("/api/profile/meta")
async def update_meta_prompt(req: MetaUpdateRequest, user_id: int = 12345):
    """Updates the adaptive style notes (meta_prompt) for the user."""
    try:
        memory_manager.update_user_profile(user_id, req.meta_prompt)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error updating meta prompt: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

# --- Cognitive Profile & Reflections Endpoints ---

@app.get("/api/profile/cognitive")
async def get_cognitive_profile(user_id: int = 12345):
    """Retrieves the inferred cognitive profile, capability matrix, and playbook strategy for a user."""
    try:
        import json
        profile = memory_manager.get_cognitive_profile(user_id)
        
        # Parse JSON fields safely with defensive defaults for cold users
        default_caps = {"strengths": [], "emerging_skills": [], "friction_points": []}
        default_style = {"abstraction_level": 0.5, "problem_solving_style": "unclassified", "motivation_profile": "unclassified"}
        
        try:
            capabilities = json.loads(profile.get("capabilities", '{}'))
        except (json.JSONDecodeError, TypeError):
            capabilities = {}
        # Merge with defaults so all keys exist
        capabilities = {**default_caps, **capabilities}
        
        try:
            cognitive_style = json.loads(profile.get("cognitive_style", '{}'))
        except (json.JSONDecodeError, TypeError):
            cognitive_style = {}
        cognitive_style = {**default_style, **cognitive_style}
        
        try:
            probing_questions = json.loads(profile.get("probing_questions", '[]'))
        except (json.JSONDecodeError, TypeError):
            probing_questions = []

        default_balance = {"Career": 70, "Health": 65, "Mindset": 75, "Habits": 60, "Relationships": 70}
        try:
            life_balance = json.loads(profile.get("life_balance", '{}')) if profile.get("life_balance") else {}
        except (json.JSONDecodeError, TypeError):
            life_balance = {}
        life_balance = {**default_balance, **life_balance}
        
        return {
            "user_id": user_id,
            "mindset": profile.get("mindset", ""),
            "capabilities": capabilities,
            "cognitive_style": cognitive_style,
            "coaching_strategy": profile.get("coaching_strategy", ""),
            "probing_questions": probing_questions,
            "life_balance": life_balance,
            "last_updated": profile.get("last_updated", "")
        }
    except Exception as e:
        logger.error(f"Error fetching cognitive profile: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.post("/api/profile/cognitive/seed")
async def seed_cognitive_profile(user_id: int = 12345):
    """Batch-processes all existing chat history to build/rebuild the user's cognitive profile."""
    import asyncio
    from app.services.reflection_agent import run_batch_reflections_for_user
    try:
        result = await run_batch_reflections_for_user(user_id, memory_manager)
        return result
    except Exception as e:
        logger.error(f"Error seeding cognitive profile: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.get("/api/profile/reflections")
async def get_reflections(user_id: int = 12345, limit: int = 20):
    """Retrieves the history of background session reflection logs."""
    try:
        reflections = memory_manager.get_mentor_reflections(user_id, limit)
        return {"reflections": reflections}
    except Exception as e:
        logger.error(f"Error fetching reflections: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

# --- Goals & Milestone Endpoints ---

@app.get("/api/goals")
async def get_goals(user_id: int = 12345):
    """Retrieves all active and completed goals for a user."""
    try:
        import json
        goals = memory_manager.get_user_goals(user_id)
        habits = memory_manager.get_goal_habits(user_id)
        # Parse checklist JSON safely for each goal
        for goal in goals:
            try:
                goal["checklist"] = json.loads(goal.get("checklist", "[]"))
            except Exception:
                goal["checklist"] = []
            goal["why"] = goal.get("why") or ""
            goal["source"] = goal.get("source") or "user"
            goal["habits"] = habits.get(goal["id"], [])
        return {"goals": goals}
    except Exception as e:
        logger.error(f"Error fetching goals: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.post("/api/goals")
async def add_goal(req: GoalCreateRequest):
    """Manually adds a new mentoring goal."""
    try:
        import json
        checklist_json = json.dumps(req.checklist) if req.checklist is not None else "[]"
        goal_id = memory_manager.add_user_goal(
            user_id=req.user_id,
            title=req.title,
            category=req.category,
            due_date=req.due_date,
            progress=0.0,
            checklist_json=checklist_json,
            timeline=req.timeline,
            why=req.why or ""
        )
        return {"status": "ok", "goal_id": goal_id}
    except Exception as e:
        logger.error(f"Error adding goal: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.put("/api/goals/{goal_id}")
async def update_goal(goal_id: int, req: GoalUpdateRequest):
    """Updates a goal's title, status, progress, checklist, due date, category or why."""
    try:
        import json
        if not await asyncio.to_thread(memory_manager.get_user_goal, goal_id, OWNER_ID):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found.")
        checklist_json = json.dumps(req.checklist) if req.checklist is not None else None
        await asyncio.to_thread(
            memory_manager.update_user_goal,
            goal_id=goal_id,
            title=req.title,
            status=req.status,
            progress=req.progress,
            checklist_json=checklist_json,
            due_date=req.due_date,
            category=req.category,
            why=req.why,
        )
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating goal {goal_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.delete("/api/goals/{goal_id}")
async def delete_goal(goal_id: int):
    """Deletes a specific goal; the habits and tasks linked to it are kept, unlinked."""
    try:
        if not await asyncio.to_thread(memory_manager.get_user_goal, goal_id, OWNER_ID):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found.")
        memory_manager.delete_user_goal(goal_id)
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting goal {goal_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

# --- Daily Briefing Endpoints ---

@app.get("/api/briefing/today")
async def get_today_briefing(user_id: int = 12345):
    """Returns today's daily progress briefing and proactive suggestions, if one exists."""
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        briefing = memory_manager.get_daily_briefing_for_date(user_id, today)
        return {"briefing": briefing}
    except Exception as e:
        logger.error(f"Error fetching daily briefing: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

@app.post("/api/briefing/generate")
async def generate_today_briefing(user_id: int = 12345):
    """Generates (or refreshes) today's daily progress analysis on demand."""
    try:
        briefing = await generate_daily_briefing(user_id, memory_manager)
        if not briefing:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Could not generate briefing at this time.")
        return {"briefing": briefing}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating daily briefing: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

# --- Local voice: speech-to-text and text-to-speech ---

MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_TTS_CHARS = 1200


CLOUD_TTS_VOICE = "en-US-AvaMultilingualNeural"
_edge_voice_names: set = set()


def _use_local_stt() -> bool:
    return voice_service.local_voice_enabled() and voice_service.stt_available()


def _use_local_tts() -> bool:
    return voice_service.local_voice_enabled() and voice_service.tts_available()


async def _edge_voices() -> list:
    import edge_tts
    voices = [v for v in await edge_tts.list_voices() if v.get("Locale", "").startswith("en-")]
    _edge_voice_names.update(v["ShortName"] for v in voices if v.get("ShortName"))
    return voices


async def _cloud_speech(text: str, voice: str, speed: float) -> bytes:
    """Edge TTS (Microsoft's free cloud voices), as an MP3."""
    import edge_tts
    if not _edge_voice_names:
        try:
            await _edge_voices()
        except Exception:
            logger.warning("Could not list Edge TTS voices; using the default voice")
    if voice not in _edge_voice_names:
        voice = CLOUD_TTS_VOICE  # e.g. a laptop voice id such as af_heart
    rate = f"{round((speed - 1) * 100):+d}%"
    chunks = []
    async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


@app.get("/api/audio/status")
async def audio_status():
    local = voice_service.local_voice_enabled()
    return {"engine": "local" if local else "cloud", "server_tts": _use_local_tts() or not local,
            "local_stt": _use_local_stt(), "local_tts": _use_local_tts()}


@app.post("/api/audio/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """Groq's free cloud Whisper by default; on this laptop only when VOICE_ENGINE=local."""
    audio_bytes = await file.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file is too large. Maximum allowed is 25 MB.")
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty.")
    if _use_local_stt():
        try:
            return {"text": await voice_service.transcribe(audio_bytes)}
        except Exception:
            logger.exception("Local transcription failed")
            raise HTTPException(status_code=500, detail="Could not transcribe that recording. Please retry.")
    result = await groq_service.transcribe_audio(audio_bytes=audio_bytes, filename=file.filename or "recording.webm")
    if "error" in result:
        raise HTTPException(status_code=502, detail=result["error"])
    return {"text": result["text"]}


@app.get("/api/audio/voices")
async def get_voices():
    """English voices: Edge TTS in the cloud, or the laptop's Kokoro voices when VOICE_ENGINE=local."""
    if _use_local_tts():
        return {"voices": await asyncio.to_thread(voice_service.list_voices), "provider": "local"}
    if voice_service.local_voice_enabled():
        return {"voices": [], "provider": "none"}
    try:
        voices = await _edge_voices()
    except Exception:
        logger.exception("Could not list Edge TTS voices")
        return {"voices": [], "provider": "edge"}
    rank = {"en-US": 0, "en-GB": 1}
    listed = [{"ShortName": v["ShortName"], "Locale": v["Locale"], "Gender": v.get("Gender"),
               "FriendlyName": v["ShortName"].split("-")[-1].replace("Neural", "") + f" ({v['Locale']})"}
              for v in voices]
    listed.sort(key=lambda v: (v["ShortName"] != CLOUD_TTS_VOICE, rank.get(v["Locale"], 2), v["Locale"], v["FriendlyName"]))
    return {"voices": listed, "provider": "edge"}


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    voice: str = Field(default=voice_service.DEFAULT_VOICE, max_length=64)
    speed: float = Field(default=1.0, ge=0.5, le=1.8)


@app.post("/api/audio/tts")
async def text_to_speech(req: SpeechRequest):
    """Speaks text: Edge TTS in the cloud (MP3), or the laptop voice (WAV) when VOICE_ENGINE=local."""
    local = voice_service.local_voice_enabled()
    if local and not voice_service.tts_available():
        raise HTTPException(status_code=503, detail="The local voice is not installed. Run scripts/setup_voice.py.")
    text = voice_service.speakable(req.text)[:MAX_TTS_CHARS]
    if not text:
        return Response(status_code=204)
    if not local:
        try:
            audio = await _cloud_speech(text, req.voice, req.speed)
        except Exception:
            logger.exception("Edge TTS failed")
            raise HTTPException(status_code=502, detail="Could not speak that reply.")
        if not audio:
            raise HTTPException(status_code=502, detail="Could not speak that reply.")
        return Response(content=audio, media_type="audio/mpeg")
    try:
        audio = await voice_service.synthesize(text, req.voice, req.speed)
    except Exception:
        logger.exception("Local speech synthesis failed")
        raise HTTPException(status_code=500, detail="Could not speak that reply.")
    return Response(content=audio, media_type="audio/wav")


class NotificationPrefsRequest(BaseModel):
    user_id: int = 12345
    quiet_start: str = Field(default="22:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    quiet_end: str = Field(default="08:00", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    max_per_day: int = Field(default=1, ge=0, le=1)
    proactive_paused: bool = False
    checkin_deadline: str = Field(default="23:59", pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    push_enabled: bool = True


@app.get("/api/settings/notifications")
async def get_notification_settings(user_id: int = 12345):
    return memory_manager.get_user_notification_prefs(user_id)


@app.put("/api/settings/notifications")
async def update_notification_settings(req: NotificationPrefsRequest):
    memory_manager.set_user_notification_prefs(req.user_id, req.model_dump(exclude={"user_id"}, exclude_unset=True))
    return {"status": "ok"}


@app.post("/api/tasks/test-push")
async def send_test_push(user_id: int = 12345):
    from app.services.notification_service import send_push
    sent = await send_push(
        user_id=user_id,
        title="Test Notification",
        body="This is a test notification from Mentor AI.",
        tag="test-push",
        respect_quiet_hours=False,
    )
    return {"status": "ok", "devices_reached": sent}


