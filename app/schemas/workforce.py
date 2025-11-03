"""
Pydantic schemas for Workforce Management operations.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class AnnotatorCapacity(BaseModel):
    """Annotator capacity information."""
    max_capacity: int = Field(description="Maximum concurrent tasks")
    active_tasks: int = Field(description="Current active task count")
    available_capacity: int = Field(description="Available task slots")
    utilization_percent: float = Field(description="Capacity utilization percentage")
    capacity_status: str = Field(description="Status: 'available', 'optimal', 'full'")
    redis_workload: int = Field(description="Workload from Redis cache")


class AnnotatorProfile(BaseModel):
    """Available annotator profile."""
    id: str
    email: str
    skills: List[str]
    clearance_level: Optional[str] = None
    rating: float
    avg_accuracy: float
    capacity: AnnotatorCapacity
    last_active: Optional[str] = None


class AvailableAnnotatorsRequest(BaseModel):
    """Request to find available annotators."""
    required_skills: Optional[List[str]] = Field(
        default=None,
        description="List of required skills"
    )
    clearance_level: Optional[str] = Field(
        default=None,
        description="Required clearance level"
    )
    min_accuracy: Optional[float] = Field(
        default=None,
        ge=0,
        le=100,
        description="Minimum accuracy percentage"
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=500,
        description="Maximum number of annotators to return"
    )


class AvailableAnnotatorsResponse(BaseModel):
    """Response with available annotators."""
    annotators: List[AnnotatorProfile]
    total_count: int
    filters_applied: Dict[str, Any]


class AnnotatorStatsResponse(BaseModel):
    """Annotator performance statistics."""
    annotator_id: str
    period_days: int
    avg_accuracy: float = Field(description="Average accuracy percentage")
    completion_rate: float = Field(description="Task completion rate")
    rating: float = Field(description="Overall rating (0-100)")
    completed_tasks: int
    total_assigned: int
    velocity: float = Field(description="Tasks completed per hour")
    earnings: float = Field(description="Total earnings in USD")
    updated_at: str


class ChurnHandlingRequest(BaseModel):
    """Request to handle annotator churn."""
    reason: str = Field(
        default='inactive',
        description="Reason for churn: 'inactive', 'quit', 'suspended'"
    )


class ChurnHandlingResponse(BaseModel):
    """Response with churn handling results."""
    annotator_id: str
    reason: str
    tasks_reassigned: int
    tasks_failed: int
    total_tasks: int


class WeakTaskType(BaseModel):
    """Task type with low performance."""
    task_type: str
    avg_accuracy: float
    sample_size: int


class CommonError(BaseModel):
    """Common error pattern."""
    error_type: str
    frequency: int


class TrainingRecommendation(BaseModel):
    """Training recommendation for annotator."""
    annotator_id: str
    training_needed: bool
    total_audits: int
    weak_task_types: List[WeakTaskType]
    common_errors: List[CommonError]
    recommended_actions: List[str]
    reason: Optional[str] = None


class InactiveAnnotator(BaseModel):
    """Inactive annotator information."""
    annotator_id: str
    email: str
    last_login: Optional[str] = None
    days_inactive: Optional[int] = None
    active_tasks: int
    should_reassign: bool


class InactiveAnnotatorsRequest(BaseModel):
    """Request to detect inactive annotators."""
    inactive_days: int = Field(
        default=7,
        ge=1,
        description="Days of inactivity threshold"
    )


class InactiveAnnotatorsResponse(BaseModel):
    """Response with inactive annotators."""
    inactive_annotators: List[InactiveAnnotator]
    total_count: int
    inactive_days_threshold: int


class WorkforceOverviewResponse(BaseModel):
    """High-level workforce statistics."""
    total_annotators: int
    active_annotators: int
    inactive_annotators: int
    total_capacity: int
    active_tasks: int
    available_capacity: int
    utilization_percent: float
    avg_accuracy: float
    avg_rating: float
    timestamp: str


class ReassignTasksRequest(BaseModel):
    """Request to reassign tasks from an annotator."""
    reason: str = Field(
        default='manual_reassignment',
        description="Reason for reassignment"
    )
    target_annotator_id: Optional[str] = Field(
        default=None,
        description="Specific annotator to reassign to (optional)"
    )


class UpdateStatsRequest(BaseModel):
    """Request to update annotator statistics."""
    period_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Period to calculate stats"
    )


class BulkStatsUpdateRequest(BaseModel):
    """Request to bulk update annotator statistics."""
    annotator_ids: Optional[List[str]] = Field(
        default=None,
        description="List of annotator IDs to update (None = all active)"
    )
    period_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Period to calculate stats"
    )


class BulkStatsUpdateResponse(BaseModel):
    """Response with bulk update results."""
    updated_count: int
    failed_count: int
    total_annotators: int
    period_days: int
    timestamp: str
