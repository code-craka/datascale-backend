from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from uuid import UUID

from app.db.session import get_db
from app.models.project import Project
from app.models.user import User
from app.models.tenant import Tenant
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.core.tenant import get_current_tenant, enforce_tenant_isolation
from app.core.exceptions import ResourceNotFoundException
from app.api.deps import get_current_client_user

router = APIRouter()


@router.post("/", response_model=ProjectResponse, status_code=201)
async def create_project(
    project: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_client_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """Create a new annotation project"""

    # Create project
    new_project = Project(
        tenant_id=current_tenant.id,
        name=project.name,
        description=project.description,
        project_type=project.project_type,
        accuracy_requirement=project.accuracy_requirement,
        sla_deadline=project.sla_deadline,
        total_tasks=project.estimated_tasks,
        task_config=project.task_config,
        guidelines=project.guidelines,
        status='draft',
        created_by=current_user.id
    )

    db.add(new_project)
    await db.commit()
    await db.refresh(new_project)

    return new_project


@router.get("/", response_model=List[ProjectResponse])
async def list_projects(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_client_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """List all projects for current tenant"""
    query = select(Project).where(
        Project.tenant_id == current_tenant.id,
        Project.deleted_at.is_(None)
    )

    if status:
        query = query.where(Project.status == status)

    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    projects = result.scalars().all()

    return projects


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_client_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """Get project details"""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()

    if not project:
        raise ResourceNotFoundException("Project")

    # Enforce tenant isolation
    await enforce_tenant_isolation(current_tenant, project.tenant_id)

    return project


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    project_update: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_client_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """Update project"""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()

    if not project:
        raise ResourceNotFoundException("Project")

    await enforce_tenant_isolation(current_tenant, project.tenant_id)

    # Update fields
    update_data = project_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(project, field, value)

    await db.commit()
    await db.refresh(project)

    return project


@router.delete("/{project_id}", status_code=204)
async def delete_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_client_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """Delete project (soft delete)"""
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()

    if not project:
        raise ResourceNotFoundException("Project")

    await enforce_tenant_isolation(current_tenant, project.tenant_id)

    # Soft delete
    from sqlalchemy.sql import func
    project.deleted_at = func.now()
    project.status = 'cancelled'

    await db.commit()

    return None
