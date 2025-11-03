from fastapi import Request, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from uuid import UUID

from app.db.session import get_db
from app.models.tenant import Tenant
from app.core.exceptions import TenantNotFoundException, TenantIsolationException


async def get_current_tenant(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> Tenant:
    """
    Extract tenant from request context

    Tenant can be determined by:
    1. Header (X-Tenant-ID)
    2. Subdomain (tenant.datascale.com)
    3. User's tenant_id from JWT (handled in get_current_user)
    """

    # Try to get tenant from header
    tenant_id_str = request.headers.get("X-Tenant-ID")

    if tenant_id_str:
        try:
            tenant_id = UUID(tenant_id_str)
            result = await db.execute(
                select(Tenant).where(Tenant.id == tenant_id)
            )
            tenant = result.scalar_one_or_none()
            if tenant:
                return tenant
        except ValueError:
            pass

    # Try to get from subdomain
    host = request.headers.get("host", "")
    if "." in host and not host.startswith("localhost"):
        subdomain = host.split(".")[0]
        result = await db.execute(
            select(Tenant).where(Tenant.slug == subdomain)
        )
        tenant = result.scalar_one_or_none()
        if tenant:
            return tenant

    raise TenantNotFoundException()


async def enforce_tenant_isolation(
    current_tenant: Tenant,
    resource_tenant_id: UUID
):
    """
    Ensure user can only access resources from their tenant
    """
    if current_tenant.id != resource_tenant_id:
        raise TenantIsolationException(
            details={
                "current_tenant_id": str(current_tenant.id),
                "resource_tenant_id": str(resource_tenant_id)
            }
        )
