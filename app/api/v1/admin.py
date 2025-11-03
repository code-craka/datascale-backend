from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Dict

from app.db.session import get_db
from app.models.user import User
from app.models.project import Project
from app.models.task import Task
from app.models.tenant import Tenant
from app.api.deps import get_current_admin

router = APIRouter()


@router.get("/stats", response_model=Dict)
async def get_platform_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_admin)
):
    """Get platform-wide statistics"""

    # Count tenants
    tenant_count = await db.execute(select(func.count(Tenant.id)))
    total_tenants = tenant_count.scalar()

    # Count users
    user_count = await db.execute(select(func.count(User.id)))
    total_users = user_count.scalar()

    # Count projects
    project_count = await db.execute(select(func.count(Project.id)))
    total_projects = project_count.scalar()

    # Count tasks
    task_count = await db.execute(select(func.count(Task.id)))
    total_tasks = task_count.scalar()

    # Count completed tasks
    completed_count = await db.execute(
        select(func.count(Task.id)).where(Task.status == 'completed')
    )
    completed_tasks = completed_count.scalar()

    return {
        "total_tenants": total_tenants,
        "total_users": total_users,
        "total_projects": total_projects,
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "completion_rate": round((completed_tasks / total_tasks * 100) if total_tasks > 0 else 0, 2)
    }
