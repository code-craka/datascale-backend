from pydantic import BaseModel, Field
from typing import Optional, Dict, List
from datetime import datetime
from uuid import UUID
from decimal import Decimal

from app.models.task import TaskStatus, ReviewStage


class TaskBase(BaseModel):
    task_type: str
    task_data: Dict
    priority: Optional[int] = 5


class TaskCreate(TaskBase):
    project_id: UUID


class TaskUpdate(BaseModel):
    status: Optional[TaskStatus] = None
    assigned_to: Optional[UUID] = None
    review_stage: Optional[ReviewStage] = None


class TaskResponse(TaskBase):
    id: UUID
    project_id: UUID
    tenant_id: UUID
    status: TaskStatus
    review_stage: ReviewStage
    assigned_to: Optional[UUID]
    assigned_at: Optional[datetime]
    quality_score: Optional[Decimal]
    cost: Optional[Decimal]
    deadline: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


# Task Routing & Assignment Schemas

class TaskEnqueueRequest(BaseModel):
    """Request to enqueue task for assignment."""
    required_skills: Optional[List[str]] = Field(
        default=None,
        description="Required annotator skills (extracted from task data if not provided)"
    )
    clearance_level: Optional[str] = Field(
        default=None,
        description="Required NDA clearance level"
    )


class AnnotatorInfo(BaseModel):
    """Annotator information for assignment response."""
    id: UUID
    email: str
    first_name: Optional[str]
    last_name: Optional[str]
    rating: Optional[Decimal]
    accuracy_score: Optional[Decimal]
    tasks_completed: int

    class Config:
        from_attributes = True


class TaskAssignmentResponse(BaseModel):
    """Response after task assignment."""
    task_id: UUID
    status: str = Field(description="Assignment status: assigned, queued, no_annotator")
    annotator: Optional[AnnotatorInfo] = Field(
        default=None,
        description="Assigned annotator (if status=assigned)"
    )
    queue_position: Optional[int] = Field(
        default=None,
        description="Position in queue (if status=queued)"
    )
    priority: int = Field(description="Calculated task priority")
    message: Optional[str] = None


class TaskPriorityInfo(BaseModel):
    """Breakdown of task priority calculation."""
    base_priority: int
    tier_weight: int
    sla_urgency: int
    calculated_priority: int
    tier: str
    hours_until_deadline: Optional[float] = None
