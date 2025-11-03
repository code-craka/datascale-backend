# Neon PostgreSQL Operations Skill

## Purpose
Perform database operations using Neon PostgreSQL with asyncpg driver, following DataScale patterns for async SQLAlchemy.

## When to Use
- Creating database models
- Writing database migrations
- Complex database queries
- JSONB operations for annotations

## Database Connection Pattern

### Environment Setup
```python
# .env file - CRITICAL: Use asyncpg driver
DATABASE_URL="postgresql+asyncpg://user:pass@host.neon.tech/db?ssl=require"

# NOT: postgresql://  (wrong - will use psycopg2)
# NOT: sslmode=require (wrong - use ssl=require for asyncpg)
```

### Database Session
```python
# app/db/session.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,  # Verify connections before use
    pool_size=10,
    max_overflow=20
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)

async def get_db():
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()
```

## Model Creation Pattern

### Basic Model
```python
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Enum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.db.base_class import Base
import uuid
from datetime import datetime

class MyModel(Base):
    __tablename__ = "my_models"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    status = Column(String(50), nullable=False, default="pending")

    # JSONB for flexible data
    metadata = Column(JSONB, nullable=True, default={})

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    tenant = relationship("Tenant", back_populates="my_models")

    # Indexes for performance
    __table_args__ = (
        Index('idx_my_models_tenant_status', 'tenant_id', 'status'),
        Index('idx_my_models_created_at', 'created_at'),
    )
```

### Model with JSONB (Annotations Pattern)
```python
from sqlalchemy import Column, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import Index

class Annotation(Base):
    __tablename__ = "annotations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # Store full annotation data in JSONB
    annotation_data = Column(JSONB, nullable=False)
    annotation_type = Column(String(50), nullable=False)  # bounding_box, polygon, etc.

    confidence_score = Column(Numeric(3, 2), nullable=True)
    time_spent = Column(Integer, nullable=True)  # seconds

    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # JSONB indexes for performance
    __table_args__ = (
        Index('idx_annotations_task', 'task_id'),
        Index('idx_annotations_type', 'annotation_type'),
        # GIN index for JSONB queries
        Index('idx_annotations_data_gin', 'annotation_data', postgresql_using='gin'),
    )
```

## JSONB Query Patterns

### Query JSONB Fields
```python
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import select

# Query where JSONB field equals value
result = await db.execute(
    select(Annotation)
    .where(Annotation.annotation_data['type'].astext == 'bounding_box')
)

# Query nested JSONB
result = await db.execute(
    select(Annotation)
    .where(Annotation.annotation_data['metadata']['quality'].astext == 'high')
)

# Query JSONB array contains
result = await db.execute(
    select(Task)
    .where(Task.required_skills.contains(['image_annotation', 'quality_control']))
)

# Check JSONB key exists
result = await db.execute(
    select(Annotation)
    .where(Annotation.annotation_data.has_key('confidence'))
)
```

### Update JSONB Fields
```python
from sqlalchemy.dialects.postgresql import insert

# Update specific JSONB field
annotation.annotation_data = {
    **annotation.annotation_data,
    'updated_at': datetime.utcnow().isoformat(),
    'status': 'verified'
}
await db.commit()

# Or use PostgreSQL JSONB operators
from sqlalchemy import func

await db.execute(
    update(Annotation)
    .where(Annotation.id == annotation_id)
    .values(
        annotation_data=func.jsonb_set(
            Annotation.annotation_data,
            '{status}',
            '"verified"'
        )
    )
)
```

## Migration Pattern (Alembic)

### Create Migration
```bash
alembic revision --autogenerate -m "add my_model table"
```

### Migration Template
```python
"""add my_model table

Revision ID: abc123
Create Date: 2024-01-01 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = 'abc123'
down_revision = 'xyz789'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table(
        'my_models',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('metadata', JSONB, nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
    )

    # Create indexes
    op.create_index('idx_my_models_tenant', 'my_models', ['tenant_id'])
    op.create_index(
        'idx_my_models_metadata_gin',
        'my_models',
        ['metadata'],
        postgresql_using='gin'
    )

def downgrade():
    op.drop_index('idx_my_models_metadata_gin')
    op.drop_index('idx_my_models_tenant')
    op.drop_table('my_models')
```

## Complex Query Patterns

### Aggregations
```python
from sqlalchemy import func, desc

# Count by status
result = await db.execute(
    select(
        Task.status,
        func.count(Task.id).label('count')
    )
    .where(Task.tenant_id == tenant_id)
    .group_by(Task.status)
)
stats = result.all()

# Average with JSONB
result = await db.execute(
    select(
        func.avg(
            Annotation.annotation_data['confidence'].astext.cast(sa.Float)
        ).label('avg_confidence')
    )
    .where(Annotation.task_id == task_id)
)
```

### Subqueries
```python
from sqlalchemy import exists

# Check if user has completed task
has_completed = await db.execute(
    select(
        exists()
        .where(
            and_(
                Task.assigned_to == user_id,
                Task.status == 'completed'
            )
        )
    )
)

# Count with subquery
subquery = (
    select(func.count(Task.id))
    .where(Task.project_id == Project.id)
    .scalar_subquery()
)

result = await db.execute(
    select(Project, subquery.label('task_count'))
    .where(Project.tenant_id == tenant_id)
)
```

### Transactions
```python
from sqlalchemy.exc import SQLAlchemyError

async def complex_operation(db: AsyncSession):
    try:
        # All operations in one transaction
        task = Task(...)
        db.add(task)

        annotation = Annotation(task_id=task.id, ...)
        db.add(annotation)

        # Update related record
        project = await db.get(Project, task.project_id)
        project.task_count += 1

        await db.commit()
        return task
    except SQLAlchemyError as e:
        await db.rollback()
        raise DatabaseException(f"Transaction failed: {str(e)}")
```

## Common Neon-Specific Issues

### SSL Connection Error
```python
# WRONG: postgresql://user:pass@host/db?sslmode=require
# RIGHT: postgresql+asyncpg://user:pass@host/db?ssl=require

# Always use:
# 1. postgresql+asyncpg:// prefix
# 2. ssl=require parameter (not sslmode)
# 3. pool_pre_ping=True in engine
```

### Connection Pooling
```python
# For Neon, use these settings
engine = create_async_engine(
    DATABASE_URL,
    pool_size=10,           # Number of persistent connections
    max_overflow=20,        # Additional connections under load
    pool_pre_ping=True,     # Test connection before use
    pool_recycle=3600,      # Recycle connections after 1 hour
)
```

### Environment Variable Override
```bash
# Shell env vars override .env file
# Always unset before running:
unset DATABASE_URL
uvicorn app.main:app --reload

# Or use start.sh script which handles this
./start.sh
```

## Testing Database Operations

```python
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from app.db.base import Base

@pytest.fixture
async def test_db():
    """Create test database session"""
    engine = create_async_engine(
        "postgresql+asyncpg://localhost/test_db?ssl=disable"
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSession(engine) as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()
```

## Performance Optimization

### Use selectinload for relationships
```python
from sqlalchemy.orm import selectinload

# Avoid N+1 queries
result = await db.execute(
    select(Project)
    .options(
        selectinload(Project.tasks),
        selectinload(Project.tenant)
    )
    .where(Project.tenant_id == tenant_id)
)
```

### Batch operations
```python
# Bulk insert
tasks = [Task(...) for _ in range(100)]
db.add_all(tasks)
await db.commit()

# Bulk update
await db.execute(
    update(Task)
    .where(Task.status == 'pending')
    .values(priority=10)
)
```
