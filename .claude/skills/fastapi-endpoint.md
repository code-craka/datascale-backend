# FastAPI Endpoint Creation Skill

## Purpose
Create FastAPI endpoints following DataScale backend patterns with proper tenant isolation, error handling, and SQLAlchemy async patterns.

## When to Use
- Creating new API endpoints
- Adding routes to existing routers
- Implementing CRUD operations with tenant isolation

## Pattern Template

```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from uuid import UUID

from app.db.session import get_db
from app.core.tenant import get_current_tenant, enforce_tenant_isolation
from app.core.exceptions import ResourceNotFoundException
from app.models.{model_name} import {ModelName}
from app.schemas.{schema_name} import {SchemaName}Create, {SchemaName}Response, {SchemaName}Update
from app.models.tenant import Tenant
from app.models.user import User
from app.core.security import get_current_user

router = APIRouter(prefix="/{resource}", tags=["{resource}"])

# CREATE
@router.post("/", response_model={SchemaName}Response, status_code=status.HTTP_201_CREATED)
async def create_{resource}(
    data: {SchemaName}Create,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Create a new {resource}.

    - Enforces tenant isolation
    - Validates user permissions
    - Returns created resource
    """
    # Create resource with tenant_id
    new_{resource} = {ModelName}(
        **data.model_dump(),
        tenant_id=current_tenant.id,
        created_by=current_user.id
    )

    db.add(new_{resource})
    await db.commit()
    await db.refresh(new_{resource})

    return new_{resource}

# LIST
@router.get("/", response_model=List[{SchemaName}Response])
async def list_{resource}s(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    List all {resource}s for current tenant.

    - Automatically filtered by tenant_id
    - Supports pagination
    """
    result = await db.execute(
        select({ModelName})
        .where({ModelName}.tenant_id == current_tenant.id)
        .offset(skip)
        .limit(limit)
    )
    {resource}s = result.scalars().all()
    return {resource}s

# GET BY ID
@router.get("/{{id}}", response_model={SchemaName}Response)
async def get_{resource}(
    id: UUID,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get a specific {resource} by ID.

    - Enforces tenant isolation
    - Returns 404 if not found or access denied
    """
    result = await db.execute(
        select({ModelName}).where({ModelName}.id == id)
    )
    {resource} = result.scalar_one_or_none()

    if not {resource}:
        raise ResourceNotFoundException("{ModelName}")

    # CRITICAL: Always enforce tenant isolation
    await enforce_tenant_isolation(current_tenant, {resource}.tenant_id)

    return {resource}

# UPDATE
@router.put("/{{id}}", response_model={SchemaName}Response)
async def update_{resource}(
    id: UUID,
    data: {SchemaName}Update,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Update a {resource}.

    - Enforces tenant isolation
    - Only updates provided fields
    """
    result = await db.execute(
        select({ModelName}).where({ModelName}.id == id)
    )
    {resource} = result.scalar_one_or_none()

    if not {resource}:
        raise ResourceNotFoundException("{ModelName}")

    await enforce_tenant_isolation(current_tenant, {resource}.tenant_id)

    # Update only provided fields
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr({resource}, field, value)

    await db.commit()
    await db.refresh({resource})

    return {resource}

# DELETE
@router.delete("/{{id}}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_{resource}(
    id: UUID,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Delete a {resource}.

    - Enforces tenant isolation
    - Permanent deletion (no soft delete)
    """
    result = await db.execute(
        select({ModelName}).where({ModelName}.id == id)
    )
    {resource} = result.scalar_one_or_none()

    if not {resource}:
        raise ResourceNotFoundException("{ModelName}")

    await enforce_tenant_isolation(current_tenant, {resource}.tenant_id)

    await db.delete({resource})
    await db.commit()

    return None
```

## Critical Requirements

1. **Tenant Isolation**: ALWAYS enforce with `enforce_tenant_isolation()`
2. **Async/Await**: Use async database sessions
3. **Error Handling**: Use custom exceptions from `app.core.exceptions`
4. **Dependencies**: Import from correct modules
5. **Response Models**: Always specify Pydantic response models
6. **Status Codes**: Use appropriate HTTP status codes

## Common Patterns

### Filtering with Multiple Conditions
```python
from sqlalchemy import and_, or_

result = await db.execute(
    select(Model)
    .where(
        and_(
            Model.tenant_id == current_tenant.id,
            Model.status == "active"
        )
    )
)
```

### Joining Relations
```python
from sqlalchemy.orm import selectinload

result = await db.execute(
    select(Model)
    .where(Model.tenant_id == current_tenant.id)
    .options(selectinload(Model.related_field))
)
```

### Complex Queries
```python
from sqlalchemy import func

result = await db.execute(
    select(Model, func.count(RelatedModel.id))
    .join(RelatedModel)
    .where(Model.tenant_id == current_tenant.id)
    .group_by(Model.id)
)
```

## Integration Steps

1. Create the router file in `app/api/v1/{resource}.py`
2. Add schemas in `app/schemas/{resource}.py`
3. Register router in `app/api/v1/__init__.py`:
   ```python
   from app.api.v1 import {resource}
   api_router.include_router({resource}.router)
   ```
4. Test the endpoint with proper tenant headers
