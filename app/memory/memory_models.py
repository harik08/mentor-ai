from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

class MemoryItem(BaseModel):
    id: Optional[int] = None
    content: str = Field(description="The actual memory or observation")
    confidence: float = Field(default=1.0, description="Confidence score from 0.0 to 1.0")
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class UserMemoryState(BaseModel):
    stable: List[MemoryItem] = Field(default_factory=list, description="Core identity, long-term interests, values")
    dynamic: List[MemoryItem] = Field(default_factory=list, description="Current goals, emotional state, routines")
    pattern: List[MemoryItem] = Field(default_factory=list, description="Behavioral patterns, tendencies")
