from sqlalchemy import Column, String, Integer, DECIMAL, DateTime, ForeignKey, Text, Enum as SQLEnum, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid
import enum

from app.db.base import Base


class ProjectStatus(str, enum.Enum):
    draft = "draft"
    active = "active"
    paused = "paused"
    completed = "completed"
    cancelled = "cancelled"


class Project(Base):
    __tablename__ = "projects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False)

    name = Column(String(255), nullable=False)
    description = Column(Text)
    project_type = Column(String(100), nullable=False)

    # Quality & SLA
    accuracy_requirement = Column(Integer, nullable=False)
    sla_deadline = Column(DateTime(timezone=True), nullable=False)

    # Task Configuration
    total_tasks = Column(Integer, default=0)
    completed_tasks = Column(Integer, default=0)
    failed_tasks = Column(Integer, default=0)

    # Financial
    budget = Column(DECIMAL(10, 2))
    cost_per_task = Column(DECIMAL(8, 4))
    total_spent = Column(DECIMAL(10, 2), default=0)

    # Status
    status = Column(SQLEnum(ProjectStatus), default=ProjectStatus.draft)

    # Metadata
    guidelines = Column(JSONB, default={})
    task_config = Column(JSONB, default={})

    created_by = Column(UUID(as_uuid=True), ForeignKey('users.id'))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at = Column(DateTime(timezone=True))

    # RLS for tenant isolation
    __table_args__ = (
        CheckConstraint('tenant_id IS NOT NULL', name='tenant_isolation'),
    )
