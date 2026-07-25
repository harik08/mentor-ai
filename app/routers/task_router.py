from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from pathlib import Path
from app.services.task_service import TaskService
from app.config.settings import settings, ENV_PATH
from app.utils.logger import get_logger

logger = get_logger(__name__)
task_router = APIRouter(prefix="/api/tasks", tags=["Tasks"])
task_service = TaskService()

class TaskCreateRequest(BaseModel):
    user_id: int = 12345
    title: str
    description: Optional[str] = ""
    schedule_time: str
    cron_expression: Optional[str] = ""
    context: Optional[str] = ""

class TaskStatusUpdateRequest(BaseModel):
    is_completed: int

class PushSubscriptionRequest(BaseModel):
    user_id: int = 12345
    subscription: dict

@task_router.get("/vapid-public-key")
async def get_vapid_public_key():
    return {"public_key": settings.VAPID_PUBLIC_KEY}

@task_router.get("/push-debug")
async def push_debug():
    """Diagnostic endpoint to troubleshoot VAPID key loading on VPS."""
    import os
    env_path = ENV_PATH
    cwd = Path.cwd()
    cwd_env = cwd / ".env"
    
    # Check what pydantic-settings resolved
    config_env_file = settings.model_config.get("env_file", "unknown")
    
    # Check if .env files exist at various paths
    env_checks = {
        "resolved_env_path": str(env_path),
        "resolved_env_exists": env_path.exists(),
        "cwd": str(cwd),
        "cwd_env_path": str(cwd_env),
        "cwd_env_exists": cwd_env.exists(),
        "config_env_file": str(config_env_file),
        "vapid_public_key_loaded": bool(settings.VAPID_PUBLIC_KEY),
        "vapid_public_key_length": len(settings.VAPID_PUBLIC_KEY),
        "vapid_private_key_loaded": bool(settings.VAPID_PRIVATE_KEY),
        "vapid_subject": settings.VAPID_SUBJECT,
        "os_env_vapid_public": bool(os.getenv("VAPID_PUBLIC_KEY", "")),
    }
    
    # If resolved .env exists, check if VAPID lines are actually in it
    if env_path.exists():
        try:
            content = env_path.read_text(encoding="utf-8")
            env_checks["env_file_has_VAPID_PUBLIC_KEY"] = "VAPID_PUBLIC_KEY=" in content
            env_checks["env_file_has_VAPID_PRIVATE_KEY"] = "VAPID_PRIVATE_KEY=" in content
            env_checks["env_file_line_count"] = len(content.splitlines())
        except Exception as e:
            env_checks["env_file_read_error"] = str(e)
    
    return env_checks

@task_router.get("/")
async def get_tasks(user_id: int = 12345):
    try:
        tasks = task_service.get_tasks(user_id)
        return {"tasks": tasks}
    except Exception as e:
        logger.error(f"Error getting tasks: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@task_router.post("/")
async def create_task(req: TaskCreateRequest):
    try:
        task_id = task_service.create_task(
            req.user_id, req.title, req.schedule_time, 
            req.description, req.cron_expression, req.context
        )
        return {"status": "ok", "task_id": task_id}
    except Exception as e:
        logger.error(f"Error creating task: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@task_router.put("/{task_id}/status")
async def update_task_status(task_id: int, req: TaskStatusUpdateRequest):
    try:
        task_service.update_task_status(task_id, req.is_completed)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error updating task status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@task_router.post("/push-subscription")
async def save_push_subscription(req: PushSubscriptionRequest):
    try:
        task_service.add_push_subscription(req.user_id, req.subscription)
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Error saving push subscription: {e}")
        raise HTTPException(status_code=500, detail=str(e))
