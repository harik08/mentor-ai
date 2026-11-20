from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import uuid
from datetime import datetime
from app.memory.memory_manager import MemoryManager
from app.utils.logger import get_logger

logger = get_logger(__name__)
routine_router = APIRouter(prefix="/api/routines", tags=["Routines"])
memory_manager = MemoryManager()

class RoutineCreateRequest(BaseModel):
    user_id: int = 12345
    name: str
    description: Optional[str] = ""
    system_instruction: str
    trigger_type: Optional[str] = "manual"
    schedule_time: Optional[str] = None
    session_behavior: Optional[str] = "new_session"

class RoutineUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    system_instruction: Optional[str] = None
    trigger_type: Optional[str] = None
    schedule_time: Optional[str] = None
    session_behavior: Optional[str] = None
    is_enabled: Optional[int] = None

@routine_router.get("/")
async def get_routines(user_id: int = 12345):
    try:
        routines = memory_manager.get_user_routines(user_id)
        return {"routines": routines}
    except Exception as e:
        logger.error(f"Error getting routines: {e}")
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@routine_router.get("/{routine_id}")
async def get_routine(routine_id: int):
    try:
        routine = memory_manager.get_user_routine(routine_id)
        if not routine:
            raise HTTPException(status_code=404, detail="Routine not found")
        return {"routine": routine}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting routine: {e}")
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@routine_router.post("/")
async def create_routine(req: RoutineCreateRequest):
    try:
        routine_id = memory_manager.add_user_routine(
            req.user_id, req.name, req.description, req.system_instruction,
            req.trigger_type, req.schedule_time, req.session_behavior
        )
        return {"status": "ok", "routine_id": routine_id}
    except Exception as e:
        logger.error(f"Error creating routine: {e}")
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@routine_router.put("/{routine_id}")
async def update_routine(routine_id: int, req: RoutineUpdateRequest):
    try:
        memory_manager.update_user_routine(
            routine_id, req.name, req.description, req.system_instruction,
            req.trigger_type, req.schedule_time, req.session_behavior, req.is_enabled
        )
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error updating routine: {e}")
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@routine_router.delete("/{routine_id}")
async def delete_routine(routine_id: int):
    try:
        memory_manager.delete_user_routine(routine_id)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error deleting routine: {e}")
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@routine_router.post("/{routine_id}/trigger")
async def trigger_routine(routine_id: int, user_id: int = 12345):
    """
    Manually triggers a routine session. 
    If a chat session already exists for this routine, switches to it (reuses it).
    Otherwise, creates a new chat session and binds it to the routine.
    """
    try:
        routine = memory_manager.get_user_routine(routine_id)
        if not routine:
            raise HTTPException(status_code=404, detail="Routine not found")
        
        session = None
        # Try to find existing session for this routine to reuse it
        session = memory_manager.get_routine_session(user_id, routine_id)
            
        if session:
            # Reuse the existing session
            session_hash = session["session_hash"]
            memory_manager.set_current_session(user_id, session_hash, session["title"])
        else:
            # Start a brand new session
            session_hash = str(uuid.uuid4())
            title = f"{routine['name']} Session"
            # Create session and set it as active
            memory_manager.set_current_session(user_id, session_hash, title)
            # Bind the routine ID to this session
            memory_manager.set_session_routine_id(session_hash, routine_id)
            
            # Send initial assistant greeting in the thread
            system_prompt = f"You are assisting the user with their routine: '{routine['name']}'. Instructions: '{routine['system_instruction']}'. Write a warm, encouraging welcome message (1-2 sentences) starting this routine chat session."
            try:
                from app.services.router import llm_router
                ai_welcome = await llm_router.get_response("Start the custom routine.", system_prompt, chat_history=[])
                memory_manager.add_chat_message(session_hash, "ai", ai_welcome)
            except Exception as welcome_err:
                logger.error(f"Failed to generate custom welcome message: {welcome_err}")
                memory_manager.add_chat_message(session_hash, "ai", f"Let's start your {routine['name']} routine. How can I help you today?")
                
        # Return the updated session details
        sessions = memory_manager.get_user_sessions(user_id)
        active_session = next((s for s in sessions if s["session_hash"] == session_hash), None)
        if not active_session:
            # Fallback if sorting or binding delayed
            active_session = {"session_hash": session_hash, "title": routine['name'] + " Session", "routine_id": routine_id}
            
        return {
            "status": "ok",
            "session_hash": session_hash,
            "session": active_session
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error triggering routine: {e}")
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")
