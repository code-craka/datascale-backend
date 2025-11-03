# Task Routing Implementation - Complete Guide

This document describes the intelligent task routing system implemented for the DataScale annotation platform.

## Overview

The task routing system intelligently assigns annotation tasks to the best available annotators based on:
- **Priority scoring**: Tenant tier + SLA urgency + base priority
- **Skill matching**: Required skills vs annotator capabilities
- **Workload balancing**: Distribute tasks evenly across annotators
- **Quality requirements**: Match annotators to accuracy requirements
- **NDA clearance**: Enforce clearance level requirements

## Architecture Components

### 1. Redis Queue Manager (`app/services/redis_queue.py`)

Manages task queue operations using Redis sorted sets with priority-based ranking.

**Key Features:**
- Priority-based task queuing (sorted sets)
- Annotator workload tracking
- Queue position tracking
- Automatic cleanup with TTL

**API:**
```python
# Enqueue task with priority
await redis_queue_manager.enqueue_task(task_id, priority, metadata)

# Get next high-priority tasks
tasks = await redis_queue_manager.get_next_tasks(limit=10)

# Track annotator workload
await redis_queue_manager.increment_annotator_workload(user_id)
await redis_queue_manager.get_annotator_workload(user_id)
```

### 2. Task Router Service (`app/services/task_routing.py`)

Core business logic for intelligent task assignment.

**Priority Calculation:**
```python
priority = base_priority + tier_weight + sla_urgency

# Tier weights
enterprise: +10
startup: +5
academic: +1

# SLA urgency
<24h until deadline: +20
<72h until deadline: +10
else: 0
```

**Annotator Selection Algorithm:**
1. Query annotators with required skills (JSONB contains check)
2. Filter by NDA clearance level
3. Filter by minimum accuracy score
4. Check current workload (max 5 concurrent tasks)
5. Rank by rating and accuracy (best first)
6. Assign to annotator with lowest workload

**Key Methods:**
```python
router = TaskRouter(db)

# Calculate task priority
priority = await router.calculate_task_priority(task, tenant, project)

# Find available annotators
annotators = await router.find_available_annotators(
    required_skills=['object_detection', 'bounding_box'],
    clearance_level='standard',
    min_accuracy=0.90
)

# Assign task to best annotator
annotator = await router.assign_task_to_annotator(task_id)

# Enqueue task for batch processing
await router.enqueue_task(task_id)

# Process queue batch
stats = await router.process_queue_batch(batch_size=10)
```

### 3. Celery Background Workers (`app/workers/tasks.py`)

Asynchronous task processing with retry logic.

**Tasks:**

**a) `process_task_queue()`**
- Runs every 10 seconds (Celery Beat)
- Processes up to 10 tasks per batch
- Automatic retry on failure (max 5 retries, 1 min delay)

**b) `assign_task_to_annotator(task_id)`**
- Assigns specific task to best annotator
- Sends WebSocket notification to annotator
- Automatic retry (max 10 retries, 5 min delay)

**Starting Workers:**
```bash
# Start Celery worker
celery -A app.workers.celery_app worker --loglevel=info

# Start Celery Beat (periodic tasks)
celery -A app.workers.celery_app beat --loglevel=info
```

### 4. WebSocket Manager (`app/websockets/manager.py`)

Real-time notifications using Socket.IO.

**Features:**
- JWT-based authentication
- Room-based messaging (user, tenant, channel)
- Redis pub/sub for multi-process support
- Event subscriptions

**Client Connection:**
```javascript
import io from 'socket.io-client';

const socket = io('http://localhost:8000', {
    path: '/socket.io',
    auth: {
        token: 'jwt_token_here',
        user_id: 'user_uuid',
        tenant_id: 'tenant_uuid'
    }
});

// Listen for task assignments
socket.on('task_assigned', (data) => {
    console.log('New task assigned:', data);
    // { type: 'task_assigned', task_id: '...', user_id: '...', data: {...} }
});

// Subscribe to channels
socket.emit('subscribe', { channel: 'task_updates' });
```

**Server-side Usage:**
```python
from app.websockets.manager import notify_task_assigned

# Notify annotator of assignment
await notify_task_assigned(
    user_id=annotator.id,
    task_id=task.id,
    task_data={'task_type': 'bounding_box', 'priority': 8}
)
```

### 5. API Endpoints (`app/api/v1/tasks.py`)

Two new endpoints for task assignment:

**POST `/api/v1/tasks/{task_id}/enqueue`** (Recommended)
- Enqueue task for asynchronous assignment
- Returns immediately with queue position
- Background worker processes assignment

**Request:**
```json
{
    "required_skills": ["object_detection", "bounding_box"],
    "clearance_level": "standard"
}
```

**Response:**
```json
{
    "task_id": "uuid",
    "status": "queued",
    "priority": 15,
    "queue_position": 3,
    "message": "Task enqueued for assignment..."
}
```

**POST `/api/v1/tasks/{task_id}/assign-now`** (High Priority)
- Immediate synchronous assignment
- Use for urgent tasks only
- May return "no_annotator" if none available

**Response (Success):**
```json
{
    "task_id": "uuid",
    "status": "assigned",
    "annotator": {
        "id": "uuid",
        "email": "annotator@example.com",
        "rating": 4.8,
        "accuracy_score": 0.95,
        "tasks_completed": 156
    },
    "priority": 15,
    "message": "Task successfully assigned"
}
```

### 6. Pydantic Schemas (`app/schemas/task.py`)

**New Schemas:**
- `TaskEnqueueRequest` - Request for task assignment
- `TaskAssignmentResponse` - Assignment result
- `AnnotatorInfo` - Annotator details
- `TaskPriorityInfo` - Priority breakdown (for debugging)

## Database Models Used

The implementation leverages existing models:

**User Model** (`app/models/user.py`):
- `skills` (JSONB): Array of skill tags
- `clearance_level` (String): NDA clearance
- `rating` (Decimal): Performance rating
- `accuracy_score` (Decimal): Quality metric
- `tasks_completed` (Integer): Task count

**Task Model** (`app/models/task.py`):
- `priority` (Integer, 1-10): Base priority
- `assigned_to` (UUID): Assigned annotator
- `status` (TaskStatus): pending, assigned, in_progress, etc.
- `deadline` (DateTime): Task deadline

**TaskQueue Model** (`app/models/task_queue.py`):
- `base_priority` (Integer): From task
- `tenant_tier_weight` (Integer): Tier bonus
- `sla_urgency_score` (Integer): Deadline urgency
- `calculated_priority` (Computed): Sum of above

**Tenant Model** (`app/models/tenant.py`):
- `tier` (TierEnum): enterprise, startup, academic
- `accuracy_requirement` (Integer): Quality threshold
- `sla_hours` (Integer): SLA deadline

## Priority Calculation Examples

### Example 1: Enterprise Task with Urgent Deadline
```
Base Priority: 7 (client-specified)
Tier Weight: 10 (enterprise)
SLA Urgency: 20 (deadline in 18 hours)
---
Total Priority: 37
```

### Example 2: Academic Task, No Rush
```
Base Priority: 5 (default)
Tier Weight: 1 (academic)
SLA Urgency: 0 (deadline in 7 days)
---
Total Priority: 6
```

### Example 3: Startup Task, Moderate Urgency
```
Base Priority: 8 (client-specified)
Tier Weight: 5 (startup)
SLA Urgency: 10 (deadline in 48 hours)
---
Total Priority: 23
```

## Skill Matching

PostgreSQL JSONB queries for skill matching:

```sql
-- Find annotators with specific skills
SELECT * FROM users
WHERE role = 'annotator'
  AND jsonb_path_exists(skills, '$[*] ? (@ == "object_detection")')
  AND jsonb_path_exists(skills, '$[*] ? (@ == "bounding_box")')
  AND accuracy_score >= 0.90
ORDER BY rating DESC, accuracy_score DESC
LIMIT 10;
```

## Usage Examples

### Scenario 1: Create and Enqueue Task

```python
from app.services.task_routing import TaskRouter

# Create task
task = Task(
    project_id=project.id,
    tenant_id=tenant.id,
    task_type='bounding_box',
    task_data={
        'image_url': 's3://bucket/image.jpg',
        'required_skills': ['object_detection', 'bounding_box']
    },
    priority=7,
    deadline=datetime.utcnow() + timedelta(hours=24)
)
db.add(task)
await db.commit()

# Enqueue for assignment
router = TaskRouter(db)
await router.enqueue_task(task.id)
```

### Scenario 2: Immediate Assignment

```python
router = TaskRouter(db)
annotator = await router.assign_task_to_annotator(
    task_id=task.id,
    required_skills=['object_detection', 'polygon'],
    clearance_level='confidential',
    max_workload=3  # Max concurrent tasks
)

if annotator:
    print(f"Assigned to {annotator.email}")
else:
    print("No suitable annotator available")
```

### Scenario 3: Check Queue Status

```python
from app.services.redis_queue import redis_queue_manager

# Queue length
length = await redis_queue_manager.get_queue_length()

# Task position
position = await redis_queue_manager.get_task_position(task_id)

# Annotator workload
workload = await redis_queue_manager.get_annotator_workload(user_id)
```

## Testing

### Unit Tests

```bash
# Test priority calculation
pytest tests/test_task_routing.py::test_calculate_priority

# Test annotator matching
pytest tests/test_task_routing.py::test_find_available_annotators

# Test queue operations
pytest tests/test_redis_queue.py
```

### Integration Tests

```bash
# End-to-end task assignment
pytest tests/test_task_assignment_flow.py

# WebSocket notifications
pytest tests/test_websocket_notifications.py
```

### Manual Testing with API

```bash
# 1. Create task
curl -X POST http://localhost:8000/api/v1/tasks \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": "uuid",
    "task_type": "bounding_box",
    "task_data": {"required_skills": ["object_detection"]},
    "priority": 7
  }'

# 2. Enqueue task
curl -X POST http://localhost:8000/api/v1/tasks/{task_id}/enqueue \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "required_skills": ["object_detection", "bounding_box"],
    "clearance_level": "standard"
  }'

# 3. Check task status
curl -X GET http://localhost:8000/api/v1/tasks/{task_id} \
  -H "Authorization: Bearer $TOKEN"
```

## Monitoring & Observability

### Celery Flower Dashboard

```bash
# Start Flower
celery -A app.workers.celery_app flower --port=5555

# Access at http://localhost:5555
```

### Redis Queue Monitoring

```bash
# Connect to Redis CLI
redis-cli

# Check queue length
ZCARD task_queue

# View top 10 tasks by priority
ZRANGE task_queue 0 9 WITHSCORES

# Check annotator workload
GET annotator:workload:{user_id}
```

### Logs

```python
import logging
logger = logging.getLogger(__name__)

# All services log extensively:
# - Task assignments
# - Priority calculations
# - Queue operations
# - WebSocket events
```

## Performance Considerations

### Redis Queue Efficiency
- **Sorted sets**: O(log N) insertion/removal
- **Queue position**: O(log N) rank operation
- **Batch processing**: Process 10 tasks per cycle (configurable)

### Database Query Optimization
- **Indexes needed**:
  - `users.skills` (GIN index for JSONB)
  - `users.rating`, `users.accuracy_score`
  - `tasks.status`, `tasks.assigned_to`
  - `task_queue.calculated_priority`

### Workload Balancing
- Maximum 5 concurrent tasks per annotator (configurable)
- Workload tracked in Redis (fast)
- Periodic cleanup of abandoned tasks

## Configuration

### Environment Variables

```bash
# Redis
REDIS_URL=redis://localhost:6379/0

# Celery
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2

# WebSocket
CORS_ORIGINS=http://localhost:3000,http://localhost:3001
```

### Tuning Parameters

In `app/services/task_routing.py`:
```python
# Tier weights
TIER_WEIGHTS = {
    TierEnum.enterprise: 10,
    TierEnum.startup: 5,
    TierEnum.academic: 1
}

# Max concurrent tasks per annotator
max_workload = 5  # Adjustable per call
```

In `app/workers/celery_app.py`:
```python
# Queue processing frequency
'schedule': 10.0,  # Every 10 seconds
```

## Error Handling

### Task Assignment Failures
- **No annotator available**: Task remains in queue
- **Database error**: Celery auto-retry (5 times, 1 min delay)
- **Redis connection error**: Falls back to database

### Retry Logic
```python
# Celery task retry
raise self.retry(
    exc=e,
    countdown=60,  # Wait before retry
    max_retries=5  # Max attempts
)
```

## Security & Tenant Isolation

### Tenant Isolation
- All queries filter by `tenant_id`
- `enforce_tenant_isolation()` called on all endpoints
- WebSocket rooms scoped by tenant

### Authentication
- JWT token required for all API calls
- WebSocket connections validate JWT
- Role-based access control (RBAC)

## Next Steps

### Phase 2: Quality Assurance (Task 2)
- Implement 4-stage QA pipeline
- Integrate with task routing
- Auto-trigger QA on task completion

### Phase 3: Dynamic Pricing (Task 3)
- Calculate task pricing dynamically
- Integrate with assignment system
- Track annotator earnings

### Advanced Features
- **Skill-based routing optimization**: ML model for best annotator prediction
- **Surge pricing**: Adjust pay during high demand
- **Predictive scaling**: Auto-scale annotator pool
- **A/B testing**: Test different routing algorithms

## Troubleshooting

### Tasks Not Being Assigned

1. Check Celery worker is running:
   ```bash
   celery -A app.workers.celery_app inspect active
   ```

2. Check Redis queue:
   ```bash
   redis-cli ZCARD task_queue
   ```

3. Check available annotators:
   ```sql
   SELECT COUNT(*) FROM users
   WHERE role = 'annotator' AND status = 'active';
   ```

### WebSocket Connection Issues

1. Verify Socket.IO is mounted:
   ```bash
   curl http://localhost:8000/socket.io/?transport=polling
   ```

2. Check CORS settings in `.env`

3. Verify Redis pub/sub working:
   ```bash
   redis-cli PING
   ```

### High Queue Depth

1. Increase Celery concurrency:
   ```bash
   celery -A app.workers.celery_app worker --concurrency=20
   ```

2. Decrease beat schedule interval (in `celery_app.py`)

3. Add more annotators to the pool

## Files Created/Modified

**New Files:**
- `app/services/redis_queue.py` (Redis queue manager)
- `app/services/task_routing.py` (Task routing logic)
- `app/websockets/__init__.py` (WebSocket package)
- `app/websockets/manager.py` (WebSocket manager)

**Modified Files:**
- `app/workers/tasks.py` (Real implementations)
- `app/workers/celery_app.py` (Beat schedule)
- `app/api/v1/tasks.py` (New endpoints)
- `app/schemas/task.py` (New schemas)
- `app/main.py` (WebSocket integration)
- `requirements.txt` (Dependencies)

## Summary

The intelligent task routing system is now fully implemented and ready for use. It provides:

✅ **Priority-based assignment** based on tenant tier and SLA
✅ **Skill matching** with PostgreSQL JSONB queries
✅ **Workload balancing** across annotators
✅ **Real-time notifications** via WebSocket
✅ **Automatic retry** with Celery
✅ **Queue management** with Redis sorted sets
✅ **Tenant isolation** enforced throughout

The system is production-ready and can handle thousands of tasks per hour with proper scaling.
