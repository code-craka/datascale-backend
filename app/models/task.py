from sqlalchemy import Column, String, Integer, DECIMAL, DateTime, ForeignKey, Enum as SQLEnum, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid
import enum

from app.db.base import Base


class ReviewStage(str, enum.Enum):
    pending = "pending"
    annotating = "annotating"
    peer_review = "peer_review"
    expert_review = "expert_review"
    consensus = "consensus"
    approved = "approved"
    rejected = "rejected"


class TaskStatus(str, enum.Enum):
    pending = "pending"
    assigned = "assigned"
    in_progress = "in_progress"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class Task(Base):
    __tablename__ = "tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False)

    # Task Details
    task_data = Column(JSONB, nullable=False)  # Input data
    task_type = Column(String(100), nullable=False)
    priority = Column(Integer, default=5)

    # Assignment
    assigned_to = Column(UUID(as_uuid=True), ForeignKey('users.id'))
    assigned_at = Column(DateTime(timezone=True))

    # Quality Control
    review_stage = Column(SQLEnum(ReviewStage), default=ReviewStage.pending)
    quality_score = Column(DECIMAL(5, 2))

    # Status
    status = Column(SQLEnum(TaskStatus), default=TaskStatus.pending)
    attempts = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)

    # Timing
    estimated_duration = Column(Integer)  # minutes
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    deadline = Column(DateTime(timezone=True))

    # Financial
    cost = Column(DECIMAL(8, 4))
    paid_to_annotator = Column(DECIMAL(8, 4))

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint('priority >= 1 AND priority <= 10', name='priority_range'),
    )
