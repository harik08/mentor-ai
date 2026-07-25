from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from app.services.task_service import TaskService
from app.config.settings import settings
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
    from app.config.settings import get_vapid_credentials
    creds = get_vapid_credentials()
    return {"public_key": creds["public_key"]}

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
