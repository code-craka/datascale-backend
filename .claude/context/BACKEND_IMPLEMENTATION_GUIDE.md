# DataScale Backend - FastAPI Implementation

## Project Setup

### Directory Structure

```
datascale-backend/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── deps.py (Dependencies)
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── auth.py
│   │       ├── projects.py
│   │       ├── tasks.py
│   │       ├── annotations.py
│   │       ├── quality.py
│   │       ├── pricing.py
│   │       └── admin.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── security.py
│   │   ├── tenant.py
│   │   └── exceptions.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── session.py
│   │   ├── base.py
│   │   └── mongodb.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── tenant.py
│   │   ├── user.py
│   │   ├── project.py
│   │   ├── task.py
│   │   └── annotation.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── tenant.py
│   │   ├── user.py
│   │   ├── project.py
│   │   └── task.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── task_routing.py
│   │   ├── quality_control.py
│   │   ├── pricing.py
│   │   └── workforce.py
│   ├── workers/
│   │   ├── __init__.py
│   │   ├── celery_app.py
│   │   └── tasks.py
│   └── utils/
│       ├── __init__.py
│       └── helpers.py
├── alembic/
│   ├── versions/
│   └── env.py
├── tests/
├── requirements.txt
├── .env.example
├── alembic.ini
├── Dockerfile
└── docker-compose.yml
```

---

## Core Files

### app/main.py

```python
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
import time
import logging

from app.api.v1 import auth, projects, tasks, annotations, quality, pricing, admin
from app.core.exceptions import AppException
from app.db.session import engine
from app.db.base import Base

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="DataScale API",
    description="Multi-Tenant Data Annotation Platform",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://datascale.com"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# GZip compression
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response

# Exception handler
@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.error_code,
            "message": exc.message,
            "details": exc.details
        },
    )

# Startup event
@app.on_event("startup")
async def startup():
    logger.info("Starting up DataScale API...")
    # Create database tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created")

# Shutdown event
@app.on_event("shutdown")
async def shutdown():
    logger.info("Shutting down DataScale API...")

# Health check
@app.get("/health", tags=["system"])
async def health_check():
    return {
        "status": "healthy",
        "version": "1.0.0"
    }

# Include routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(projects.router, prefix="/api/v1/projects", tags=["projects"])
app.include_router(tasks.router, prefix="/api/v1/tasks", tags=["tasks"])
app.include_router(annotations.router, prefix="/api/v1/annotations", tags=["annotations"])
app.include_router(quality.router, prefix="/api/v1/quality", tags=["quality"])
app.include_router(pricing.router, prefix="/api/v1/pricing", tags=["pricing"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
```

### app/config.py

```python
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # App
    APP_NAME: str = "DataScale"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # Database
    DATABASE_URL: str
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 40
    
    # MongoDB
    MONGODB_URL: str
    MONGODB_DB_NAME: str = "datascale"
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # JWT
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    
    # AWS S3
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    S3_BUCKET_NAME: Optional[str] = None
    S3_REGION: str = "us-east-1"
    
    # Stripe
    STRIPE_SECRET_KEY: Optional[str] = None
    STRIPE_WEBHOOK_SECRET: Optional[str] = None
    
    # Email
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    EMAIL_FROM: str = "noreply@datascale.com"
    
    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"
    
    # Security
    ALLOWED_HOSTS: list = ["*"]
    CORS_ORIGINS: list = ["http://localhost:3000"]
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()
```

### app/core/tenant.py

```python
from fastapi import Request, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.models.tenant import Tenant
from app.models.user import User
from typing import Optional

async def get_current_tenant(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> Tenant:
    """
    Extract tenant from request context
    
    Tenant can be determined by:
    1. Subdomain (tenant.datascale.com)
    2. Custom domain (client-company.com)
    3. Header (X-Tenant-ID)
    4. User's tenant_id from JWT
    """
    
    # Try to get tenant from header
    tenant_id = request.headers.get("X-Tenant-ID")
    
    if tenant_id:
        tenant = await db.get(Tenant, tenant_id)
        if tenant:
            return tenant
    
    # Try to get from subdomain
    host = request.headers.get("host", "")
    if "." in host:
        subdomain = host.split(".")[0]
        result = await db.execute(
            "SELECT * FROM tenants WHERE slug = :slug",
            {"slug": subdomain}
        )
        tenant = result.fetchone()
        if tenant:
            return tenant
    
    # If authenticated, get from user
    # (This would require getting current user first)
    
    raise HTTPException(
        status_code=400,
        detail="Tenant not found"
    )

async def enforce_tenant_isolation(
    tenant: Tenant,
    resource_tenant_id: str
):
    """
    Ensure user can only access resources from their tenant
    """
    if tenant.id != resource_tenant_id:
        raise HTTPException(
            status_code=403,
            detail="Access denied to resource from different tenant"
        )
```

### app/models/tenant.py

```python
from sqlalchemy import Column, String, Integer, DECIMAL, DateTime, JSON, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid
import enum

from app.db.base import Base

class TierEnum(enum.Enum):
    academic = "academic"
    startup = "startup"
    enterprise = "enterprise"

class SubscriptionStatusEnum(enum.Enum):
    trial = "trial"
    active = "active"
    past_due = "past_due"
    cancelled = "cancelled"

class Tenant(Base):
    __tablename__ = "tenants"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False)
    tier = Column(SQLEnum(TierEnum), nullable=False)
    
    # Subscription
    subscription_status = Column(
        SQLEnum(SubscriptionStatusEnum), 
        default=SubscriptionStatusEnum.trial
    )
    subscription_started_at = Column(DateTime(timezone=True))
    subscription_ends_at = Column(DateTime(timezone=True))
    monthly_budget = Column(DECIMAL(10, 2))
    
    # SLA Configuration
    accuracy_requirement = Column(Integer, default=85)
    sla_hours = Column(Integer, default=168)
    max_concurrent_projects = Column(Integer, default=3)
    
    # Billing
    billing_email = Column(String(255))
    stripe_customer_id = Column(String(255))
    
    # Metadata
    settings = Column(JSON, default={})
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), 
        server_default=func.now(), 
        onupdate=func.now()
    )
    deleted_at = Column(DateTime(timezone=True))
```

### app/api/v1/projects.py

```python
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from uuid import UUID

from app.db.session import get_db
from app.core.tenant import get_current_tenant, enforce_tenant_isolation
from app.models.tenant import Tenant
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services.pricing import DynamicPricingEngine

router = APIRouter()

@router.post("/", response_model=ProjectResponse)
async def create_project(
    project: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Create a new annotation project
    """
    
    # Calculate project pricing
    pricing_engine = DynamicPricingEngine()
    pricing = await pricing_engine.calculate_project_price(
        project_data=project.dict(),
        db=db
    )
    
    # Create project
    new_project = Project(
        tenant_id=current_tenant.id,
        name=project.name,
        description=project.description,
        project_type=project.project_type,
        accuracy_requirement=project.accuracy_requirement,
        sla_deadline=project.sla_deadline,
        total_tasks=project.estimated_tasks,
        budget=pricing['total_price'],
        cost_per_task=pricing['per_task_price'],
        task_config=project.task_config,
        guidelines=project.guidelines,
        status='draft'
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
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    List all projects for current tenant
    """
    query = db.query(Project).filter(
        Project.tenant_id == current_tenant.id
    )
    
    if status:
        query = query.filter(Project.status == status)
    
    projects = await query.offset(skip).limit(limit).all()
    return projects

@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get project details
    """
    project = await db.get(Project, project_id)
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Enforce tenant isolation
    await enforce_tenant_isolation(current_tenant, project.tenant_id)
    
    return project

@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    project_update: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Update project
    """
    project = await db.get(Project, project_id)
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    await enforce_tenant_isolation(current_tenant, project.tenant_id)
    
    # Update fields
    for field, value in project_update.dict(exclude_unset=True).items():
        setattr(project, field, value)
    
    await db.commit()
    await db.refresh(project)
    
    return project

@router.delete("/{project_id}")
async def delete_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Delete project (soft delete)
    """
    project = await db.get(Project, project_id)
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    await enforce_tenant_isolation(current_tenant, project.tenant_id)
    
    # Soft delete
    project.deleted_at = func.now()
    project.status = 'cancelled'
    
    await db.commit()
    
    return {"message": "Project deleted successfully"}
```

---

## Database Migrations (Alembic)

### alembic/versions/001_initial_schema.py

```python
"""Initial schema

Revision ID: 001
Revises: 
Create Date: 2025-01-01 00:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = '001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # Create tenants table
    op.create_table(
        'tenants',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(100), unique=True, nullable=False),
        sa.Column('tier', sa.String(50), nullable=False),
        sa.Column('subscription_status', sa.String(50), default='trial'),
        sa.Column('subscription_started_at', sa.DateTime(timezone=True)),
        sa.Column('subscription_ends_at', sa.DateTime(timezone=True)),
        sa.Column('monthly_budget', sa.DECIMAL(10, 2)),
        sa.Column('accuracy_requirement', sa.Integer, default=85),
        sa.Column('sla_hours', sa.Integer, default=168),
        sa.Column('max_concurrent_projects', sa.Integer, default=3),
        sa.Column('billing_email', sa.String(255)),
        sa.Column('stripe_customer_id', sa.String(255)),
        sa.Column('settings', postgresql.JSONB, default={}),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now()),
        sa.Column('deleted_at', sa.DateTime(timezone=True))
    )
    
    # Create users table
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), 
                  sa.ForeignKey('tenants.id', ondelete='CASCADE')),
        sa.Column('email', sa.String(255), unique=True, nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('role', sa.String(50), nullable=False),
        sa.Column('status', sa.String(50), default='active'),
        sa.Column('first_name', sa.String(100)),
        sa.Column('last_name', sa.String(100)),
        sa.Column('avatar_url', sa.Text),
        sa.Column('skills', postgresql.JSONB, default=[]),
        sa.Column('clearance_level', sa.String(50)),
        sa.Column('hourly_rate', sa.DECIMAL(8, 2)),
        sa.Column('rating', sa.DECIMAL(3, 2), default=0),
        sa.Column('tasks_completed', sa.Integer, default=0),
        sa.Column('accuracy_score', sa.DECIMAL(5, 2), default=0),
        sa.Column('email_verified_at', sa.DateTime(timezone=True)),
        sa.Column('last_login_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now())
    )
    
    # Create indexes
    op.create_index('idx_users_tenant', 'users', ['tenant_id', 'role'])
    op.create_index('idx_users_email', 'users', ['email'])

def downgrade():
    op.drop_table('users')
    op.drop_table('tenants')
```

---

## Celery Workers

### app/workers/celery_app.py

```python
from celery import Celery
from app.config import settings

celery_app = Celery(
    "datascale_workers",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour
    task_soft_time_limit=3000,  # 50 minutes
)

# Auto-discover tasks
celery_app.autodiscover_tasks(['app.workers'])
```

### app/workers/tasks.py

```python
from celery import Task
from app.workers.celery_app import celery_app
from app.db.session import SessionLocal
from app.services.task_routing import TaskRouter
from app.services.quality_control import QualityAssuranceEngine

@celery_app.task(bind=True, name="assign_task_to_annotator")
def assign_task_to_annotator(self: Task, task_id: str):
    """
    Background task to assign task to best available annotator
    """
    db = SessionLocal()
    try:
        router = TaskRouter()
        annotator_id = router.assign_task_to_annotator(task_id, db)
        
        if annotator_id:
            return {"status": "assigned", "annotator_id": annotator_id}
        else:
            # Retry in 5 minutes if no annotator available
            raise self.retry(countdown=300, max_retries=10)
            
    finally:
        db.close()

@celery_app.task(name="run_quality_check")
def run_quality_check(annotation_id: str):
    """
    Background task to run quality assurance pipeline
    """
    db = SessionLocal()
    try:
        qa_engine = QualityAssuranceEngine()
        result = qa_engine.automated_qa_check(annotation_id, db)
        return result
    finally:
        db.close()

@celery_app.task(name="process_task_queue")
def process_task_queue():
    """
    Periodic task to process queued tasks
    """
    db = SessionLocal()
    try:
        # Get high priority tasks
        # Assign to annotators
        # Send notifications
        pass
    finally:
        db.close()
```

---

## Docker Setup

### Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY ./app ./app
COPY ./alembic ./alembic
COPY ./alembic.ini .

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Run migrations and start server
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
```

### docker-compose.yml

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: datascale
      POSTGRES_USER: datascale
      POSTGRES_PASSWORD: datascale_password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    networks:
      - datascale_network

  mongodb:
    image: mongo:7
    environment:
      MONGO_INITDB_ROOT_USERNAME: datascale
      MONGO_INITDB_ROOT_PASSWORD: datascale_password
    volumes:
      - mongo_data:/data/db
    ports:
      - "27017:27017"
    networks:
      - datascale_network

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    networks:
      - datascale_network
    volumes:
      - redis_data:/data

  backend:
    build: ..
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    volumes:
      - ./app:/app/app
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql+asyncpg://datascale:datascale_password@postgres:5432/datascale
      MONGODB_URL: mongodb://datascale:datascale_password@mongodb:27017
      REDIS_URL: redis://redis:6379/0
      SECRET_KEY: your-secret-key-change-in-production
    depends_on:
      - postgres
      - mongodb
      - redis
    networks:
      - datascale_network

  celery_worker:
    build: ..
    command: celery -A app.workers.celery_app worker --loglevel=info
    volumes:
      - ./app:/app/app
    environment:
      DATABASE_URL: postgresql+asyncpg://datascale:datascale_password@postgres:5432/datascale
      MONGODB_URL: mongodb://datascale:datascale_password@mongodb:27017
      REDIS_URL: redis://redis:6379/0
      CELERY_BROKER_URL: redis://redis:6379/1
      CELERY_RESULT_BACKEND: redis://redis:6379/2
    depends_on:
      - postgres
      - mongodb
      - redis
    networks:
      - datascale_network

  celery_beat:
    build: ..
    command: celery -A app.workers.celery_app beat --loglevel=info
    volumes:
      - ./app:/app/app
    environment:
      DATABASE_URL: postgresql+asyncpg://datascale:datascale_password@postgres:5432/datascale
      REDIS_URL: redis://redis:6379/0
      CELERY_BROKER_URL: redis://redis:6379/1
    depends_on:
      - redis
    networks:
      - datascale_network

volumes:
  postgres_data:
  mongo_data:
  redis_data:

networks:
  datascale_network:
    driver: bridge
```

---

## Environment Variables

### .env.example

```bash
# App Configuration
APP_NAME=DataScale
APP_VERSION=1.0.0
DEBUG=false

# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/datascale
DATABASE_POOL_SIZE=20
DATABASE_MAX_OVERFLOW=40

# MongoDB
MONGODB_URL=mongodb://user:password@localhost:27017
MONGODB_DB_NAME=datascale

# Redis
REDIS_URL=redis://localhost:6379/0

# JWT
SECRET_KEY=your-super-secret-key-change-this
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=30

# AWS S3
AWS_ACCESS_KEY_ID=your-aws-key
AWS_SECRET_ACCESS_KEY=your-aws-secret
S3_BUCKET_NAME=datascale-uploads
S3_REGION=us-east-1

# Stripe
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...

# Email (SendGrid/SMTP)
SMTP_HOST=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USER=apikey
SMTP_PASSWORD=your-sendgrid-api-key
EMAIL_FROM=noreply@datascale.com

# Celery
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2

# Security
ALLOWED_HOSTS=*
CORS_ORIGINS=http://localhost:3000,https://datascale.com
```

---

## requirements.txt

```txt
# FastAPI
fastapi==0.104.1
uvicorn[standard]==0.24.0
python-multipart==0.0.6

# Database
sqlalchemy==2.0.23
asyncpg==0.29.0
alembic==1.12.1
motor==3.3.2  # Async MongoDB driver

# Redis & Caching
redis==5.0.1
hiredis==2.2.3

# Celery (Background tasks)
celery[redis]==5.3.4
flower==2.0.1  # Celery monitoring

# Authentication & Security
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.6
bcrypt==4.1.1

# Validation
pydantic==2.5.0
pydantic-settings==2.1.0
email-validator==2.1.0

# AWS
boto3==1.29.7

# Payments
stripe==7.7.0

# HTTP Client
httpx==0.25.2
aiohttp==3.9.1

# Image Processing
pillow==10.1.0
opencv-python==4.8.1.78

# Utilities
python-dotenv==1.0.0
structlog==23.2.0

# Testing
pytest==7.4.3
pytest-asyncio==0.21.1
pytest-cov==4.1.0
httpx==0.25.2

# Code Quality
black==23.12.0
isort==5.13.2
flake8==6.1.0
mypy==1.7.1
```

---

## Running the Application

### Local Development

```bash
# 1. Clone repository
git clone https://github.com/yourorg/datascale-backend.git
cd datascale-backend

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment variables
cp .env.example .env
# Edit .env with your configuration

# 5. Start PostgreSQL, MongoDB, Redis
# Using Docker Compose:
docker-compose up -d postgres mongodb redis

# 6. Run database migrations
alembic upgrade head

# 7. Start FastAPI server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 8. Start Celery worker (in another terminal)
celery -A app.workers.celery_app worker --loglevel=info

# 9. Start Celery beat (in another terminal)
celery -A app.workers.celery_app beat --loglevel=info
```

### Docker

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f backend

# Run migrations
docker-compose exec backend alembic upgrade head

# Stop services
docker-compose down
```

### API Documentation

Once running, visit:
- Swagger UI: http://localhost:8000/api/docs
- ReDoc: http://localhost:8000/api/redoc

---

## Next Steps

1. ✅ Complete all model definitions
2. ⏳ Implement authentication (JWT + OAuth)
3. ⏳ Build all API endpoints
4. ⏳ Add comprehensive tests
5. ⏳ Set up CI/CD pipeline
6. ⏳ Deploy to staging environment

This provides a solid foundation for the DataScale backend!
