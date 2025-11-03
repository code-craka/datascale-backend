# DataScale Backend

Multi-tenant data annotation platform backend built with FastAPI and PostgreSQL (Neon DB).

## Features

✅ **Multi-tenant architecture** with complete data isolation
✅ **Neon PostgreSQL** for all data storage (no MongoDB needed)
✅ **JWT authentication** with role-based access control
✅ **Priority-based task routing** (Enterprise > Startup > Academic)
✅ **Dynamic pricing engine** with surge pricing
✅ **Celery background workers** for async processing
✅ **RESTful API** with automatic OpenAPI documentation
✅ **Docker support** for easy deployment

## Tech Stack

- **Framework:** FastAPI 0.104+
- **Language:** Python 3.11+
- **Database:** Neon PostgreSQL (with asyncpg driver)
- **Cache/Queue:** Redis 7
- **Background Tasks:** Celery 5.3+
- **ORM:** SQLAlchemy 2.0 (async)
- **Migrations:** Alembic
- **Authentication:** JWT (python-jose)

## Quick Start

### Prerequisites

- Python 3.11+
- Neon PostgreSQL account (or local PostgreSQL)
- Redis (local or Docker)

### Local Development

1. **Clone and setup virtual environment:**

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
```

2. **Install dependencies:**

```bash
pip install -r requirements.txt
```

3. **Configure environment:**

```bash
cp .env.example .env
# Edit .env with your Neon database URL and other settings
```

Your `.env` should have:
```
DATABASE_URL="postgresql://user:pass@ep-xxx.neon.tech/dbname?sslmode=require"
SECRET_KEY=your-secret-key
```

4. **Run migrations:**

```bash
alembic upgrade head
```

5. **Start Redis (if not using Docker):**

```bash
# macOS
brew services start redis

# Ubuntu
sudo systemctl start redis

# Or use Docker
docker run -d -p 6379:6379 redis:7-alpine
```

6. **Start the application:**

```bash
# Terminal 1: API Server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2: Celery Worker
celery -A app.workers.celery_app worker --loglevel=info

# Terminal 3: Celery Beat (optional, for periodic tasks)
celery -A app.workers.celery_app beat --loglevel=info
```

7. **Access the API:**

- API: http://localhost:8000
- Interactive docs: http://localhost:8000/api/docs
- ReDoc: http://localhost:8000/api/redoc
- Health check: http://localhost:8000/health

### Docker Development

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

## Database Schema

### Core Tables

- **tenants** - Multi-tenant root (Academic/Startup/Enterprise tiers)
- **users** - All user types (clients, annotators, reviewers, admins)
- **projects** - Annotation projects with SLA and quality requirements
- **tasks** - Individual annotation tasks
- **annotations** - Annotation data stored in JSONB (no MongoDB needed!)
- **quality_audits** - Quality control records
- **task_queue** - Priority-based task routing
- **invoices** - Billing records
- **audit_logs** - Compliance and security logs

## API Endpoints

### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login and get JWT token
- `GET /api/v1/auth/me` - Get current user info
- `POST /api/v1/auth/refresh` - Refresh access token

### Projects
- `POST /api/v1/projects` - Create project
- `GET /api/v1/projects` - List projects
- `GET /api/v1/projects/{id}` - Get project details
- `PUT /api/v1/projects/{id}` - Update project
- `DELETE /api/v1/projects/{id}` - Delete project

### Tasks
- `POST /api/v1/tasks` - Create task
- `GET /api/v1/tasks` - List tasks
- `GET /api/v1/tasks/{id}` - Get task details
- `PUT /api/v1/tasks/{id}` - Update task

### Annotations
- `POST /api/v1/annotations` - Create annotation
- `GET /api/v1/annotations/task/{task_id}` - List annotations for task
- `GET /api/v1/annotations/{id}` - Get annotation details
- `PUT /api/v1/annotations/{id}` - Update annotation

### Pricing
- `POST /api/v1/pricing/calculate` - Calculate dynamic pricing

### Admin
- `GET /api/v1/admin/stats` - Get platform statistics

## Database Migrations

```bash
# Create a new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1

# View migration history
alembic history

# View current version
alembic current
```

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_auth.py
```

## Code Quality

```bash
# Format code
black app/
isort app/

# Lint
flake8 app/

# Type checking
mypy app/
```

## Architecture Highlights

### Multi-Tenancy

All resources are isolated by tenant. Every API endpoint enforces tenant isolation:

```python
await enforce_tenant_isolation(current_tenant, resource.tenant_id)
```

### Task Priority System

Tasks are prioritized based on:
- Tenant tier (Enterprise: +10, Startup: +5, Academic: +1)
- SLA urgency (<24h: +20, <72h: +10)
- Base priority (1-10)

### JSONB for Annotations

Instead of MongoDB, we use PostgreSQL's JSONB for flexible annotation data:

```sql
CREATE TABLE annotations (
    id UUID PRIMARY KEY,
    task_id UUID,
    annotation_data JSONB  -- Stores full annotation with nested data
);
```

## Environment Variables

See `.env.example` for all available configuration options.

Required variables:
- `DATABASE_URL` - Neon PostgreSQL connection string
- `SECRET_KEY` - JWT secret key
- `REDIS_URL` - Redis connection string

## Deployment

### Production Checklist

- [ ] Set `DEBUG=false`
- [ ] Use strong `SECRET_KEY`
- [ ] Configure production `DATABASE_URL`
- [ ] Set up SSL/TLS
- [ ] Configure CORS origins
- [ ] Set up monitoring (Sentry)
- [ ] Enable backups
- [ ] Set up CI/CD pipeline

### Docker Production

```bash
# Build image
docker build -t datascale-backend .

# Run with environment file
docker run -p 8000:8000 --env-file .env datascale-backend
```

## Contributing

1. Create a feature branch
2. Make your changes
3. Run tests and linters
4. Submit a pull request

## License

MIT License

## Support

For issues and questions, please create an issue in the GitHub repository.
