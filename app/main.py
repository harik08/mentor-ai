from fastapi import FastAPI, HTTPException, status, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from contextlib import asynccontextmanager
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import uuid
import json
import re
import asyncio
from datetime import datetime

from app.utils.logger import get_logger
from app.memory.memory_manager import MemoryManager
from app.memory.memory_retriever import format_memories_for_prompt
from app.memory.vector_store import VectorMemoryManager
from app.scheduler.summarization_scheduler import start_summarization_scheduler
from app.scheduler.memory_consolidator import start_consolidation_scheduler
from app.scheduler.task_scheduler import start_task_scheduler
from app.scheduler.routine_scheduler import start_routine_scheduler
from app.scheduler.proactive_intervention_scheduler import start_proactive_intervention_scheduler
from app.scheduler.accountability_scheduler import start_accountability_scheduler
from app.services.router import llm_router
from app.services.daily_briefing_service import generate_daily_briefing
from app.prompts.dynamic_prompt import generate_dynamic_prompt
from app.services.cognitive_analyzer import CognitiveAnalyzer
from app.services.groq_service import groq_service
from app.config.settings import settings
from app.routers.task_router import task_router
from app.routers.routine_router import routine_router
from app.routers.mentor_authority_router import router as mentor_authority_router
from app.routers.life_audit_router import router as life_audit_router
from app.routers.tracker_router import router as tracker_router
from app.routers.checkin_router import router as checkin_router
from app.scheduler.checkin_scheduler import start_checkin_scheduler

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
    
    # Start proactive intervention scheduler
    proactive_intervention_task = start_proactive_intervention_scheduler()
    logger.info("Background proactive intervention scheduler started.")
    
    # Start accountability scheduler (P9)
    accountability_task = start_accountability_scheduler(memory_manager)
    logger.info("Background accountability scheduler started.")

    # Start daily check-in scheduler (Workstream E)
    checkin_task = start_checkin_scheduler(memory_manager)
    logger.info("Background daily check-in scheduler started.")
    
    yield  # The app is running
    
    # Shutdown actions
    logger.info("Shutting down FastAPI application...")
    
    # Cancel background schedulers
    summarization_task.cancel()
    consolidation_task.cancel()
    task_scheduler_task.cancel()
    routine_scheduler_task.cancel()
    proactive_intervention_task.cancel()
    accountability_task.cancel()
    checkin_task.cancel()
    logger.info("Background schedulers stopped.")

# Initialize FastAPI app with the lifespan context manager
app = FastAPI(
    title="AI Mentor Backend",
    description="REST Backend system for the personal AI mentor React Web Chat",
    lifespan=lifespan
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

app.include_router(task_router)
app.include_router(routine_router)
app.include_router(mentor_authority_router)
app.include_router(life_audit_router)
app.include_router(tracker_router)
app.include_router(checkin_router)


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
    user_id: int = 12345
    session_hash: str
    message: str = Field(..., max_length=8000)
    chat_history: Optional[List[Dict[str, str]]] = None # For temporary/client-side history context
    web_search: Optional[bool] = False
    deep_search: Optional[bool] = False

class ResearchExecuteRequest(BaseModel):
    user_id: int = 12345
    session_hash: str
    query: str
    plan: Dict[str, Any]

class FeedbackRequest(BaseModel):
    user_id: int = 12345
    session_hash: str
    user_message: str
    ai_response: str
    rating: str  # "thumbs_up" or "thumbs_down"

class MemoryCreateRequest(BaseModel):
    user_id: int = 12345
    category: str = "stable"
    content: str
    confidence: Optional[float] = 1.0

class MemoryUpdateRequest(BaseModel):
    content: str
    confidence: Optional[float] = None

class MetaUpdateRequest(BaseModel):
    meta_prompt: str

class GoalCreateRequest(BaseModel):
    user_id: int = 12345
    title: str
    category: str
    due_date: Optional[str] = ""
    checklist: Optional[List[Dict[str, Any]]] = None

class GoalUpdateRequest(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    progress: Optional[float] = None
    checklist: Optional[List[Dict[str, Any]]] = None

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.get("/api/sessions/{session_hash}/history")
async def get_history(session_hash: str):
    """Retrieves conversation history for a specific session."""
    try:
        if session_hash == "temporary":
            return {"history": []}
            
        history = memory_manager.get_session_history(session_hash, limit=100)
        return {"history": history}
    except Exception as e:
        logger.error(f"Error fetching history: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.get("/api/profile/focus")
async def get_focus_profile(user_id: int = 12345):
    """Retrieves focus profile merged with machine-derived metrics and sufficiency flags (P12)."""
    try:
        profile = memory_manager.get_focus_profile(user_id)
        return {"status": "ok", "profile": profile}
    except Exception as e:
        logger.error(f"Error fetching focus profile for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.delete("/api/sessions/{session_hash}")
async def delete_session(session_hash: str):
    """Deletes the chat session, SQLite history, summaries, and ChromaDB vector memories."""
    try:
        # 1. Delete vectors from ChromaDB
        vector_memory.delete_session_interactions(session_hash)
        
        # 2. Delete entries from SQLite database
        memory_manager.delete_session(session_hash)
        
        return {"status": "ok", "deleted_session": session_hash}
    except Exception as e:
        logger.error(f"Error deleting session {session_hash}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

class MessageStatusUpdateRequest(BaseModel):
    session_hash: Optional[str] = None
    message_id: Optional[int] = None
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))



_active_streams: set[str] = set()


@app.post("/api/chat/stream")
async def chat_stream(req: ChatStreamRequest):
    """Handles an incoming chat message, processes memories/monologue, and streams the reply."""
    if req.session_hash in _active_streams and req.session_hash != "temporary":
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="A response is already generating for this session.")

    _active_streams.add(req.session_hash)
    try:
        is_temporary = req.session_hash == "temporary"
        
        # 1. Save user message to database (if not temporary)
        if not is_temporary:
            await asyncio.to_thread(memory_manager.add_chat_message, req.session_hash, "user", req.message)
            await asyncio.to_thread(memory_manager.increment_interaction, req.user_id)
        
        # 2. Retrieve structured memories (profile style/adaptive notes)
        memory_context = await asyncio.to_thread(format_memories_for_prompt, req.user_id, memory_manager)
        
        # INTERCEPT: If Deep Search is enabled, generate a Research Plan instead of normal chat
        if req.deep_search:
            from app.services.research_service import generate_research_plan
            plan = await generate_research_plan(req.message)
            async def plan_generator():
                try:
                    yield f"[RESEARCH_PLAN] {json.dumps(plan)}\n"
                finally:
                    _active_streams.discard(req.session_hash)
            return StreamingResponse(
                plan_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache, no-transform",
                    "Connection": "keep-alive",
                    "Content-Encoding": "identity",
                    "X-Accel-Buffering": "no"
                }
            )
        
        # 3. Retrieve Semantic Vector Memories (skip for temporary to isolate it)
        semantic_history = ""
        if not is_temporary:
            semantic_history = await asyncio.to_thread(vector_memory.retrieve_relevant_context, req.user_id, req.message)
        
        # 4. Fetch per-chat history (token-aware selection for persistent chats)
        if is_temporary:
            chat_history = req.chat_history or []
        else:
            chat_history = await asyncio.to_thread(
                memory_manager.select_history,
                req.session_hash,
                token_budget=getattr(settings, "HISTORY_TOKEN_BUDGET", 6000),
                min_turns=getattr(settings, "HISTORY_MIN_TURNS", 8)
            )
            # Avoid sending the current message twice in LLM history
            if chat_history and chat_history[-1].get("role") == "user" and chat_history[-1].get("content") == req.message:
                chat_history = chat_history[:-1]

        # 4.5 Accountability State Packet & Temporal Summary
        state_packet = ""
        temporal_summary = ""
        if getattr(settings, "ACC_ENABLED", True) and not is_temporary:
            try:
                from app.accountability.engine import compute_state
                from app.accountability.context_packet import build_state_packet
                from app.accountability import store
                from app.utils.temporal_context import get_temporal_summary
                
                acc_state = compute_state(req.user_id)
                state_packet = build_state_packet(req.user_id, acc_state, max_tokens=getattr(settings, "STATE_PACKET_TOKEN_BUDGET", 450))
                
                last_msg_time = store.get_last_user_message_at(req.user_id)
                temporal_summary = get_temporal_summary(req.user_id, last_message_time=last_msg_time)
            except Exception as acc_err:
                logger.error(f"Failed to build accountability state packet: {acc_err}")

        # 5. Cognitive Analysis
        cognitive_state = await CognitiveAnalyzer.analyze_state(req.message, chat_history)
        logger.info(f"Cognitive monologue completed: {cognitive_state.get('internal_thought', '')}")
        
        # 5.5 Optional Web Search Grounding
        web_search_context = ""
        if req.web_search:
            try:
                from app.services.search_service import perform_web_search
                web_search_context = await perform_web_search(req.message)
            except Exception as search_err:
                logger.error(f"Failed to perform web search: {search_err}")
                
        # 5.6 Proactive & Auto-Execution Task and Directive Extraction
        extracted_task = cognitive_state.get("extracted_task")
        extracted_directive = cognitive_state.get("extracted_directive")
        suggested_bridge = cognitive_state.get("suggested_action_bridge")
        
        if extracted_directive and not is_temporary:
            directive_text = extracted_directive.get("directive")
            if directive_text:
                logger.info(f"Mentor assigned directive: {directive_text}")
                memory_manager.create_mentor_directive(req.user_id, directive_text)
                
        if extracted_task and not is_temporary:
            logger.info(f"Task extracted: {extracted_task.get('title')}, auto_execute: {extracted_task.get('auto_execute')}")
            if extracted_task.get("auto_execute"):
                try:
                    from app.services.task_service import TaskService
                    task_svc = TaskService()
                    t_id = task_svc.create_task(
                        user_id=req.user_id,
                        title=extracted_task.get("title", "Reminder"),
                        schedule_time=extracted_task.get("schedule_time", ""),
                        description=extracted_task.get("description", ""),
                        cron_expression=extracted_task.get("cron_expression", "")
                    )
                    extracted_task["task_id"] = t_id
                    extracted_task["auto_executed"] = True
                    logger.info(f"Auto-created scheduled task ID: {t_id}")
                except Exception as task_err:
                    logger.error(f"Failed to auto-execute task creation: {task_err}")

        if suggested_bridge and not is_temporary:
            logger.info(f"Action bridge extracted: {suggested_bridge.get('suggested_goal_title')}, auto_execute: {suggested_bridge.get('auto_execute')}")
            if suggested_bridge.get("auto_execute"):
                try:
                    g_id = memory_manager.add_user_goal(
                        user_id=req.user_id,
                        title=suggested_bridge.get("suggested_goal_title", "Focus Goal"),
                        category=suggested_bridge.get("category", "General"),
                        progress=0.0,
                        timeline=suggested_bridge.get("timeline", "short-term")
                    )
                    suggested_bridge["goal_id"] = g_id
                    suggested_bridge["auto_executed"] = True
                    logger.info(f"Auto-created goal ID: {g_id}")
                except Exception as goal_err:
                    logger.error(f"Failed to auto-execute goal creation: {goal_err}")
        
        # 6. Generate system prompt
        routine_instruction = ""
        if not is_temporary:
            routine_id = memory_manager.get_session_routine_id(req.session_hash)
            if routine_id:
                routine = memory_manager.get_user_routine(routine_id)
                if routine and routine.get("is_enabled", 1) == 1:
                    routine_instruction = routine.get("system_instruction", "")

        full_prompt = generate_dynamic_prompt(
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
            temporal_context=temporal_summary
        )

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
        
        async def event_generator():
            try:
                accumulated_response = []
                
                # Stream the real cognitive monologue / internal thought
                internal_thought = cognitive_state.get("internal_thought", "Analyzing context...")
                yield f"[THOUGHT] {internal_thought}\n"
                    
                # Send the task proposal if exists
                if extracted_task and not is_temporary:
                    yield f"[TASK_PROPOSAL] {json.dumps(extracted_task)}\n"
                    
                # Send the action bridge proposal if exists
                if suggested_bridge and not is_temporary:
                    yield f"[ACTION_BRIDGE] {json.dumps(suggested_bridge)}\n"
                    
                yield "[CONTENT] "
                    
                try:
                    response_models = [m.strip() for m in settings.RESPONSE_FALLBACK_MODELS.split(",") if m.strip()]
                    # Stream the content chunks
                    async for chunk in llm_router.get_response_stream(
                        user_message=req.message,
                        system_prompt=full_prompt,
                        chat_history=chat_history,
                        override_models=response_models
                    ):
                        accumulated_response.append(chunk)
                        yield chunk
                except Exception as stream_err:
                    logger.error(f"Streaming error occurred: {stream_err}")
                    yield " [AI Mentor Connection Error]"
                
                # Save the final compiled AI response with metadata (skip for temporary)
                full_reply = "".join(accumulated_response)
                if full_reply and not is_temporary:
                    try:
                        # Propose-only confirmation parser (P10 / Q5)
                        clean_reply = full_reply
                        final_action_bridge = suggested_bridge
                        confirm_matches = re.findall(r'\[CONFIRM_DONE\](.*?)\[/CONFIRM_DONE\]', full_reply, re.DOTALL)
                        if confirm_matches:
                            for cm in confirm_matches:
                                try:
                                    cm_data = json.loads(cm)
                                    final_action_bridge = {"type": "confirm_done", "data": cm_data, "status": "pending"}
                                except Exception:
                                    pass
                            clean_reply = re.sub(r'\s*\[CONFIRM_DONE\].*?\[/CONFIRM_DONE\]\s*', ' ', full_reply, flags=re.DOTALL).strip()


                        task_prop_json = json.dumps(extracted_task) if extracted_task else None
                        task_stat = ("scheduled" if (extracted_task and extracted_task.get("auto_execute")) else "pending") if extracted_task else None
                        action_br_json = json.dumps(final_action_bridge) if final_action_bridge else None
                        
                        await asyncio.to_thread(
                            memory_manager.add_chat_message,
                            req.session_hash, "ai", clean_reply,
                            task_proposal=task_prop_json,
                            task_status=task_stat,
                            action_bridge=action_br_json
                        )
                        await asyncio.to_thread(
                            vector_memory.add_interaction,
                            req.user_id, req.message, clean_reply, session_hash=req.session_hash
                        )
                        logger.info(f"Successfully saved AI response with metadata for session {req.session_hash}")
                        
                        # Proactively check and run summarization in the background
                        try:
                            from app.scheduler.summarization_scheduler import check_and_summarize_active_session
                            asyncio.create_task(
                                check_and_summarize_active_session(req.user_id, req.session_hash, memory_manager)
                            )
                        except Exception as bg_err:
                            logger.error(f"Failed to start background active-session summarization task: {bg_err}")
                    except Exception as save_err:
                        logger.error(f"Error saving chat reply: {save_err}")
                
                # Emit stream completion sentinel
                yield "\n[STREAM_END]\n"
            finally:
                _active_streams.discard(req.session_hash)
                    
        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "Content-Encoding": "identity",
                "X-Accel-Buffering": "no"
            }
        )
        
    except Exception as e:
        _active_streams.discard(req.session_hash)
        logger.error(f"Error starting chat stream: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


# --- Deep Research Execution Endpoint ---

@app.post("/api/chat/research_execute")
async def execute_deep_research(req: ResearchExecuteRequest):
    """Executes a previously approved deep research plan and streams the synthesized result."""
    try:
        from app.services.research_service import execute_research_stream
        
        async def research_generator():
            accumulated_response = []
            yield "[THOUGHT] Executing deep research plan...\n"
            yield "[CONTENT] "
            
            try:
                async for chunk in execute_research_stream(req.query, req.plan):
                    accumulated_response.append(chunk)
                    yield chunk
            except Exception as stream_err:
                logger.error(f"Deep Research stream error: {stream_err}")
                yield "\n[Error executing research. Please try again later.]"
                
            full_reply = "".join(accumulated_response)
            if full_reply and req.session_hash != "temporary":
                try:
                    await asyncio.to_thread(
                        memory_manager.add_chat_message,
                        req.session_hash, "ai", full_reply,
                        task_proposal=None,
                        task_status=None,
                        action_bridge=None
                    )
                    await asyncio.to_thread(
                        vector_memory.add_interaction,
                        req.user_id, req.query, full_reply, session_hash=req.session_hash
                    )
                except Exception as save_err:
                    logger.error(f"Error saving research response: {save_err}")

            yield "\n[STREAM_END]\n"

        return StreamingResponse(
            research_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "Content-Encoding": "identity",
                "X-Accel-Buffering": "no"
            }
        )
    except Exception as e:
        logger.error(f"Error starting deep research stream: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

# --- Feedback Endpoints ---

@app.post("/api/feedback")
async def submit_feedback(req: FeedbackRequest):
    """Saves a thumbs up/down feedback rating for an AI response."""
    try:
        if req.rating not in ("thumbs_up", "thumbs_down"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rating must be 'thumbs_up' or 'thumbs_down'")
        memory_manager.save_feedback(req.user_id, req.session_hash, req.user_message, req.ai_response, req.rating)
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving feedback: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.get("/api/feedback/stats")
async def get_feedback_stats(user_id: int = 12345):
    """Returns feedback statistics for the user."""
    try:
        stats = memory_manager.get_feedback_stats(user_id)
        return stats
    except Exception as e:
        logger.error(f"Error fetching feedback stats: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

# --- Memory Management Endpoints ---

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.post("/api/memories")
async def create_memory(req: MemoryCreateRequest):
    """Creates a new structured memory item for the user."""
    try:
        memory_id = memory_manager.add_single_memory(req.user_id, req.category, req.content, req.confidence or 1.0)
        return {"status": "ok", "memory_id": memory_id}
    except Exception as e:
        logger.error(f"Error creating memory: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: int):
    """Deletes a specific memory item by ID."""
    try:
        memory_manager.delete_memory(memory_id)
        return {"status": "ok", "deleted_id": memory_id}
    except Exception as e:
        logger.error(f"Error deleting memory {memory_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.put("/api/memories/{memory_id}")
async def update_memory(memory_id: int, req: MemoryUpdateRequest):
    """Updates a specific memory item's content and optionally confidence."""
    try:
        memory_manager.update_memory(memory_id, req.content, req.confidence)
        return {"status": "ok", "updated_id": memory_id}
    except Exception as e:
        logger.error(f"Error updating memory {memory_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.put("/api/profile/meta")
async def update_meta_prompt(req: MetaUpdateRequest, user_id: int = 12345):
    """Updates the adaptive style notes (meta_prompt) for the user."""
    try:
        memory_manager.update_user_profile(user_id, req.meta_prompt)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error updating meta prompt: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.get("/api/profile/reflections")
async def get_reflections(user_id: int = 12345, limit: int = 20):
    """Retrieves the history of background session reflection logs."""
    try:
        reflections = memory_manager.get_mentor_reflections(user_id, limit)
        return {"reflections": reflections}
    except Exception as e:
        logger.error(f"Error fetching reflections: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

# --- Goals & Milestone Endpoints ---

@app.get("/api/goals")
async def get_goals(user_id: int = 12345):
    """Retrieves all active and completed goals for a user."""
    try:
        import json
        goals = memory_manager.get_user_goals(user_id)
        # Parse checklist JSON safely for each goal
        for goal in goals:
            try:
                goal["checklist"] = json.loads(goal.get("checklist", "[]"))
            except Exception:
                goal["checklist"] = []
        return {"goals": goals}
    except Exception as e:
        logger.error(f"Error fetching goals: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
            checklist_json=checklist_json
        )
        return {"status": "ok", "goal_id": goal_id}
    except Exception as e:
        logger.error(f"Error adding goal: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.put("/api/goals/{goal_id}")
async def update_goal(goal_id: int, req: GoalUpdateRequest):
    """Updates a goal progress, status, checklist items, or title."""
    try:
        import json
        checklist_json = json.dumps(req.checklist) if req.checklist is not None else None
        memory_manager.update_user_goal(
            goal_id=goal_id,
            title=req.title,
            status=req.status,
            progress=req.progress,
            checklist_json=checklist_json
        )
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error updating goal {goal_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.delete("/api/goals/{goal_id}")
async def delete_goal(goal_id: int):
    """Deletes a specific goal."""
    try:
        memory_manager.delete_user_goal(goal_id)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error deleting goal {goal_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

# --- Audio Transcription ---

@app.post("/api/audio/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """Receives an audio file and returns transcription text via Groq Whisper API."""
    try:
        # Validate file size (25 MB limit for Groq free tier)
        max_size = 25 * 1024 * 1024  # 25 MB
        audio_bytes = await file.read()

        if len(audio_bytes) > max_size:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Audio file is too large ({len(audio_bytes) / (1024*1024):.1f} MB). Maximum allowed is 25 MB."
            )

        if len(audio_bytes) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Audio file is empty."
            )

        result = await groq_service.transcribe_audio(
            audio_bytes=audio_bytes,
            filename=file.filename or "recording.webm",
        )

        if "error" in result:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=result["error"]
            )

        return {"text": result["text"]}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in audio transcription: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


# --- Text to Speech (TTS) ---

_TTS_VOICE_CACHE: dict[str, set] = {}
DEFAULT_TTS_VOICE = "en-US-AvaMultilingualNeural"
MAX_TTS_CHARS = 1200


async def _valid_edge_voices() -> set:
    import edge_tts
    if "names" not in _TTS_VOICE_CACHE:
        try:
            voices = await edge_tts.list_voices()
            _TTS_VOICE_CACHE["names"] = {v.get("ShortName") for v in voices if v.get("ShortName")}
        except Exception as e:
            logger.error(f"Could not list edge-tts voices: {e}")
            return set()
    return _TTS_VOICE_CACHE["names"]


@app.get("/api/audio/voices")
async def get_voices():
    """Lists all available English voices using edge-tts."""
    try:
        import edge_tts
        voices = await edge_tts.list_voices()

        english_voices = []
        for voice in voices:
            if voice.get("Locale", "").startswith("en-"):
                english_voices.append({
                    "ShortName": voice.get("ShortName"),
                    "FriendlyName": voice.get("FriendlyName", "").replace("Neural", "") or voice.get("ShortName", "").split("-")[-1].replace("Neural", ""),
                    "Locale": voice.get("Locale"),
                    "Gender": voice.get("Gender")
                })

        def sort_key(v):
            locale = v["Locale"]
            if locale == "en-US":
                priority = 0
            elif locale == "en-GB":
                priority = 1
            else:
                priority = 2
            return (priority, locale, v["FriendlyName"])

        english_voices.sort(key=sort_key)
        return {"voices": english_voices, "provider": "edge"}
    except Exception as e:
        logger.error(f"Error listing voices: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.get("/api/audio/tts")
async def text_to_speech(
    text: str,
    voice: Optional[str] = DEFAULT_TTS_VOICE,
    rate: Optional[str] = "+0%",
    pitch: Optional[str] = "+0Hz",
):
    """
    Fallback synthesiser for clients with no usable device voice.
    Normal clients speak locally via the Web Speech API and never call this.
    """
    if not text.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Text cannot be empty.")

    clipped = text.strip()[:MAX_TTS_CHARS]
    chosen = voice or DEFAULT_TTS_VOICE

    known = await _valid_edge_voices()
    if known and chosen not in known:
        logger.warning(f"Unknown TTS voice '{chosen}', falling back to {DEFAULT_TTS_VOICE}")
        chosen = DEFAULT_TTS_VOICE

    try:
        import edge_tts
        communicate = edge_tts.Communicate(clipped, chosen, rate=rate, pitch=pitch)

        async def audio_generator():
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]

        return StreamingResponse(
            audio_generator(),
            media_type="audio/mpeg",
            headers={
                "Cache-Control": "public, max-age=3600",
                "Content-Disposition": "inline; filename=tts.mp3",
                "X-TTS-Voice": chosen,
            },
        )
    except Exception as e:
        logger.error(f"Error in TTS synthesis (voice={chosen}): {e}")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"TTS failed: {e}")


class NotificationPrefsRequest(BaseModel):
    user_id: int = 12345
    quiet_start: str = "22:00"
    quiet_end: str = "08:00"
    max_per_day: int = 3
    checkin_deadline: str = "23:59"
    push_enabled: bool = True


@app.get("/api/settings/notifications")
async def get_notification_settings(user_id: int = 12345):
    return memory_manager.get_user_notification_prefs(user_id)


@app.put("/api/settings/notifications")
async def update_notification_settings(req: NotificationPrefsRequest):
    memory_manager.set_user_notification_prefs(req.user_id, req.model_dump(exclude={"user_id"}))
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


