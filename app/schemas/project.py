from pydantic import BaseModel
from typing import Optional, Dict
from datetime import datetime
from uuid import UUID
from decimal import Decimal

from app.models.project import ProjectStatus


class ProjectBase(BaseModel):
    name: str
    description: Optional[str] = None
    project_type: str
    accuracy_requirement: int
    sla_deadline: datetime


class ProjectCreate(ProjectBase):
    estimated_tasks: int
    task_config: Optional[Dict] = {}
    guidelines: Optional[Dict] = {}


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[ProjectStatus] = None
    task_config: Optional[Dict] = None
    guidelines: Optional[Dict] = None


class ProjectResponse(ProjectBase):
    id: UUID
    tenant_id: UUID
    status: ProjectStatus
    total_tasks: int
    completed_tasks: int
    failed_tasks: int
    budget: Optional[Decimal]
    cost_per_task: Optional[Decimal]
    total_spent: Decimal
    created_by: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
