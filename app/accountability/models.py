"""
app/accountability/models.py — Data models, Enums, and Dataclasses for the Accountability Architecture.
"""
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime


class InstanceStatus(str, Enum):
    PENDING = "pending"
    DONE = "done"
    SKIPPED = "skipped"
    MISSED = "missed"
    UNKNOWN = "unknown"


class CommitmentKind(str, Enum):
    HABIT = "habit"
    TASK = "task"
    DIRECTIVE = "directive"


class CommitmentSource(str, Enum):
    USER = "user"
    MENTOR = "mentor"
    SYSTEM = "system"


@dataclass
class Commitment:
    id: int
    user_id: int
    title: str
    description: str = ""
    kind: str = "habit"
    source: str = "user"
    schedule_json: str = '{"freq":"daily"}'
    time_of_day: str = ""
    grace_minutes: int = 0
    start_date: str = ""
    end_date: str = ""
    deadline_date: str = ""
    is_active: int = 1
    priority: int = 2
    current_streak: int = 0
    longest_streak: int = 0
    last_completed_on: str = ""
    goal_id: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class CommitmentInstance:
    id: int
    commitment_id: int
    user_id: int
    due_date: str
    due_time: str = ""
    status: str = "pending"
    completed_at: Optional[str] = None
    recorded_by: str = ""
    note: str = ""
    skip_reason: str = ""
    notified_at: Optional[str] = None
    reminder_count: int = 0
    created_at: Optional[str] = None


@dataclass
class AccountabilityEvent:
    id: int
    user_id: int
    event_type: str
    severity: int = 2
    subject_type: str = ""
    subject_id: Optional[int] = None
    payload_json: str = "{}"
    dedupe_key: str = ""
    status: str = "new"
    handled_at: Optional[str] = None
    created_at: Optional[str] = None


@dataclass
class AccountabilityState:
    date: str
    due_today: List[Dict[str, Any]] = field(default_factory=list)
    completed_today: List[Dict[str, Any]] = field(default_factory=list)
    missed_yesterday: List[Dict[str, Any]] = field(default_factory=list)
    overdue: List[Dict[str, Any]] = field(default_factory=list)
    repeated_failures: List[Dict[str, Any]] = field(default_factory=list)
    streaks: List[Dict[str, Any]] = field(default_factory=list)
    upcoming_deadlines: List[Dict[str, Any]] = field(default_factory=list)
    stalled_goals: List[Dict[str, Any]] = field(default_factory=list)
    active_goals: List[Dict[str, Any]] = field(default_factory=list)
    completed_goals_recent: List[Dict[str, Any]] = field(default_factory=list)
    last_checkin_hours: Optional[float] = None
    compliance_7d: Optional[float] = None
    unresolved: List[Dict[str, Any]] = field(default_factory=list)
