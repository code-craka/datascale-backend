from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid
import enum

from app.db.base import Base


class FailureReason(str, enum.Enum):
    repeated_assignment_failure = "repeated_assignment_failure"
    max_rework_attempts_exceeded = "max_rework_attempts_exceeded"
    quality_failure_unrecoverable = "quality_failure_unrecoverable"
    sla_breach_critical = "sla_breach_critical"
    annotator_unavailable = "annotator_unavailable"
    technical_error = "technical_error"
    other = "other"


class DeadLetterStatus(str, enum.Enum):
    pending_review = "pending_review"
    under_investigation = "under_investigation"
    resolved = "resolved"
    archived = "archived"


class DeadLetterTask(Base):
    """
    Queue for tasks that repeatedly fail assignment or recovery.
    Requires manual admin review and intervention.
    Auto-archived after 30 days.
    """
    __tablename__ = "dead_letter_tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False, index=True)

    # Failure information
    failure_reason = Column(SQLEnum(FailureReason), nullable=False)
    failure_count = Column(Integer, default=1)  # Number of times this task failed
    failure_details = Column(JSONB)  # Detailed error information
    # Example structure:
    # {
    #   "errors": ["No annotators available", "SLA deadline passed"],
    #   "last_attempted_at": "2025-01-15T10:30:00Z",
    #   "attempted_annotators": ["uuid1", "uuid2"],
    #   "rework_count": 3
    # }

    # Status and resolution
    status = Column(SQLEnum(DeadLetterStatus), default=DeadLetterStatus.pending_review)
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey('users.id'))
    review_notes = Column(Text)
    resolution_action = Column(Text)  # What action was taken to resolve

    # Tracking
    first_failed_at = Column(DateTime(timezone=True), server_default=func.now())
    last_failed_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True))
    resolved_at = Column(DateTime(timezone=True))
    archived_at = Column(DateTime(timezone=True))

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
