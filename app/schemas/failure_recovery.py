"""
Pydantic schemas for failure recovery endpoints.
"""

from pydantic import BaseModel, Field, UUID4
from typing import Optional, List, Dict, Any
from datetime import datetime
from app.models.dead_letter_task import FailureReason, DeadLetterStatus


# Task Draft Schemas
class TaskDraftBase(BaseModel):
    task_id: UUID4
    draft_data: Dict[str, Any]
    completion_percentage: int = Field(ge=0, le=100)
    time_spent: int = Field(ge=0, description="Time spent in seconds")
    notes: Optional[str] = None


class TaskDraftCreate(TaskDraftBase):
    user_id: UUID4


class TaskDraftResponse(TaskDraftBase):
    id: UUID4
    user_id: UUID4
    version: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Dead Letter Task Schemas
class DeadLetterTaskResponse(BaseModel):
    id: UUID4
    task_id: UUID4
    tenant_id: UUID4
    failure_reason: FailureReason
    failure_count: int
    failure_details: Dict[str, Any]
    status: DeadLetterStatus
    reviewed_by: Optional[UUID4] = None
    review_notes: Optional[str] = None
    resolution_action: Optional[str] = None
    first_failed_at: datetime
    last_failed_at: datetime
    reviewed_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    archived_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class DeadLetterTaskUpdate(BaseModel):
    status: Optional[DeadLetterStatus] = None
    review_notes: Optional[str] = None
    resolution_action: Optional[str] = None


# Recovery Operation Schemas
class AbandonmentCheckResponse(BaseModel):
    abandoned_tasks_found: int
    reassigned_successfully: int
    failed_reassignment: List[str]
    drafts_saved: List[str]
    threshold_hours: int


class SLABreachCheckResponse(BaseModel):
    total_at_risk: int
    breached: int
    warned: int
    escalated: int
    warning_threshold_hours: int


class ReworkTaskCreate(BaseModel):
    task_id: UUID4
    failure_reason: str
    qa_details: Dict[str, Any]


class ReworkTaskResponse(BaseModel):
    rework_task_id: Optional[UUID4] = None
    original_task_id: UUID4
    status: str
    message: str
    rework_count: int


class PartialSaveRequest(BaseModel):
    task_id: UUID4
    user_id: Optional[UUID4] = None


class PartialSaveResponse(BaseModel):
    saved: bool
    draft_id: Optional[UUID4] = None
    task_id: UUID4
    message: str


class TaskEscalateRequest(BaseModel):
    priority: int = Field(ge=1, le=10, default=10)
    reason: str


class TaskEscalateResponse(BaseModel):
    task_id: UUID4
    old_priority: int
    new_priority: int
    escalated: bool
    message: str


class CleanupResponse(BaseModel):
    archived_dead_letter_tasks: int
    cutoff_days: int
    message: str


class RecoveryMetricsResponse(BaseModel):
    abandonment_rate: float = Field(description="Percentage of tasks abandoned")
    rework_rate: float = Field(description="Percentage of tasks requiring rework")
    sla_breach_rate: float = Field(description="Percentage of tasks breaching SLA")
    recovery_success_rate: float = Field(description="Percentage of recovered tasks completed successfully")
    dead_letter_tasks: int = Field(description="Number of tasks in dead letter queue")
    period_days: int
    total_tasks_assigned: int
    total_tasks_completed: int


# Dead Letter Queue Filters
class DeadLetterFilters(BaseModel):
    tenant_id: Optional[UUID4] = None
    status: Optional[DeadLetterStatus] = None
    limit: int = Field(default=100, ge=1, le=1000)
