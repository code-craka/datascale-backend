# Quick Start: Task Routing System

Get the intelligent task routing system up and running in 5 minutes.

## Prerequisites

- Python 3.11+
- Redis running on localhost:6379
- PostgreSQL (Neon) database configured

## Step 1: Install Dependencies

```bash
pip install -r requirements.txt
```

Key new dependencies:
- `python-socketio==5.10.0` - WebSocket support
- `redis==5.0.1` - Already installed

## Step 2: Start Redis

```bash
# Option 1: Docker
docker run -d -p 6379:6379 redis:7-alpine

# Option 2: Docker Compose
docker-compose up -d redis

# Option 3: Local Redis
redis-server
```

Verify Redis is running:
```bash
redis-cli ping
# Expected output: PONG
```

## Step 3: Start FastAPI Server

```bash
# Ensure DATABASE_URL is unset (avoid conflicts)
unset DATABASE_URL

# Start server
./start.sh

# OR manually:
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Expected output:
```
INFO: WebSocket support enabled at /socket.io
INFO: Application startup complete.
INFO: Uvicorn running on http://0.0.0.0:8000
```

## Step 4: Start Celery Worker

In a new terminal:

```bash
# Activate virtual environment
source venv/bin/activate

# Start Celery worker
celery -A app.workers.celery_app worker --loglevel=info
```

Expected output:
```
[tasks]
  . assign_task_to_annotator
  . process_task_queue
  . run_quality_check
```

## Step 5: Start Celery Beat (Periodic Tasks)

In another terminal:

```bash
# Activate virtual environment
source venv/bin/activate

# Start Celery beat
celery -A app.workers.celery_app beat --loglevel=info
```

Expected output:
```
Scheduler: Sending due task process-task-queue-every-10-seconds
```

## Step 6: Test the System

### 6.1 Create Test Data

```bash
# Login to get JWT token
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "admin@example.com",
    "password": "password123"
  }'

# Save the access_token from response
export TOKEN="your_jwt_token_here"
```

### 6.2 Create a Task

```bash
curl -X POST http://localhost:8000/api/v1/tasks \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "project_id": "existing_project_uuid",
    "task_type": "bounding_box",
    "task_data": {
      "image_url": "https://example.com/image.jpg",
      "required_skills": ["object_detection", "bounding_box"]
    },
    "priority": 7
  }'

# Save the task_id from response
export TASK_ID="task_uuid_here"
```

### 6.3 Enqueue Task for Assignment

```bash
curl -X POST "http://localhost:8000/api/v1/tasks/$TASK_ID/enqueue" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "required_skills": ["object_detection", "bounding_box"],
    "clearance_level": "standard"
  }'
```

Expected response:
```json
{
  "task_id": "uuid",
  "status": "queued",
  "priority": 17,
  "queue_position": 0,
  "message": "Task enqueued for assignment. Assignment will be processed shortly."
}
```

### 6.4 Check Assignment Status

```bash
curl -X GET "http://localhost:8000/api/v1/tasks/$TASK_ID" \
  -H "Authorization: Bearer $TOKEN"
```

Within 10 seconds, the task should be assigned:
```json
{
  "id": "uuid",
  "status": "assigned",
  "assigned_to": "annotator_uuid",
  "assigned_at": "2025-11-02T12:34:56",
  ...
}
```

## Step 7: Monitor the System

### Check Celery Worker Logs

You should see:
```
[INFO] Processing task queue...
[INFO] Task {task_id} assigned to annotator {annotator_id}
[INFO] Queue processed: 1 assigned, 0 waiting, 0 failed
```

### Check Redis Queue

```bash
redis-cli

# View queue length
ZCARD task_queue

# View top tasks by priority
ZRANGE task_queue 0 9 WITHSCORES

# Check annotator workload
GET annotator:workload:{user_id}
```

### Access API Documentation

Open in browser:
- Swagger UI: http://localhost:8000/api/docs
- ReDoc: http://localhost:8000/api/redoc

## Step 8: Test WebSocket (Optional)

### Install Socket.IO client

```bash
npm install socket.io-client
# or
pip install python-socketio[client]
```

### Connect from JavaScript

```javascript
const io = require('socket.io-client');

const socket = io('http://localhost:8000', {
    path: '/socket.io',
    auth: {
        token: 'your_jwt_token',
        user_id: 'annotator_uuid',
        tenant_id: 'tenant_uuid'
    }
});

socket.on('connected', (data) => {
    console.log('Connected:', data);
});

socket.on('task_assigned', (data) => {
    console.log('New task assigned:', data);
    // { type: 'task_assigned', task_id: '...', user_id: '...', data: {...} }
});
```

### Connect from Python

```python
import socketio

sio = socketio.Client()

@sio.event
def connect():
    print('Connected to WebSocket')

@sio.event
def task_assigned(data):
    print('New task assigned:', data)

sio.connect(
    'http://localhost:8000',
    socketio_path='/socket.io',
    auth={
        'token': 'your_jwt_token',
        'user_id': 'annotator_uuid',
        'tenant_id': 'tenant_uuid'
    }
)

sio.wait()
```

## Common Issues

### Issue: Celery worker not finding tasks

**Solution:** Ensure autodiscover is working:
```python
# In app/workers/celery_app.py
celery_app.autodiscover_tasks(['app.workers'])
```

### Issue: Redis connection refused

**Solution:** Check Redis is running:
```bash
redis-cli ping
# If fails: redis-server
```

### Issue: No annotators available

**Solution:** Create test annotator:
```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "annotator@example.com",
    "password": "password123",
    "role": "annotator",
    "skills": ["object_detection", "bounding_box"],
    "clearance_level": "standard"
  }'
```

### Issue: WebSocket mount error

**Solution:** Ensure python-socketio is installed:
```bash
pip install python-socketio==5.10.0
```

## Monitoring Dashboard (Optional)

Start Celery Flower for visual monitoring:

```bash
celery -A app.workers.celery_app flower --port=5555
```

Access at: http://localhost:5555

## Running All Services

For convenience, use this script:

```bash
#!/bin/bash
# start-all.sh

# Terminal 1: Redis
docker-compose up -d redis

# Terminal 2: FastAPI
./start.sh &

# Terminal 3: Celery Worker
celery -A app.workers.celery_app worker --loglevel=info &

# Terminal 4: Celery Beat
celery -A app.workers.celery_app beat --loglevel=info &

# Terminal 5: Flower (optional)
celery -A app.workers.celery_app flower --port=5555 &

echo "All services started!"
echo "API: http://localhost:8000"
echo "API Docs: http://localhost:8000/api/docs"
echo "Flower: http://localhost:5555"
```

## Next Steps

1. **Create sample data**: Projects, tasks, annotators
2. **Test different priority scenarios**: Enterprise vs Academic tasks
3. **Monitor queue depth**: Watch tasks being assigned
4. **Test WebSocket notifications**: See real-time assignment alerts
5. **Review logs**: Understand the routing decisions

## Full Workflow Example

```bash
# 1. Create enterprise tenant
POST /api/v1/tenants
{
  "name": "Acme Corp",
  "tier": "enterprise",
  "accuracy_requirement": 95,
  "sla_hours": 24
}

# 2. Create project with tight deadline
POST /api/v1/projects
{
  "name": "Urgent Vehicle Detection",
  "tenant_id": "acme_uuid",
  "sla_deadline": "2025-11-03T12:00:00Z"  # 24 hours
}

# 3. Create high-priority task
POST /api/v1/tasks
{
  "project_id": "project_uuid",
  "task_type": "bounding_box",
  "priority": 9,
  "deadline": "2025-11-03T12:00:00Z"
}

# 4. Enqueue task
POST /api/v1/tasks/{task_id}/enqueue
{
  "required_skills": ["vehicle_detection", "bounding_box"],
  "clearance_level": "confidential"
}

# Result: Priority = 9 (base) + 10 (enterprise) + 20 (urgent) = 39
# Task will be assigned within 10 seconds to best available annotator
```

## Success Indicators

✅ FastAPI server running on port 8000
✅ Redis responding to PING
✅ Celery worker showing 3 registered tasks
✅ Celery beat scheduler running every 10 seconds
✅ WebSocket mounted at /socket.io
✅ Tasks being assigned automatically
✅ Queue depth decreasing over time

## Debugging

Enable debug logging:

```python
# app/config.py
DEBUG = True

# In code
import logging
logging.basicConfig(level=logging.DEBUG)
```

Check specific components:

```python
# Test Redis connection
from app.services.redis_queue import redis_queue_manager
await redis_queue_manager.get_queue_length()

# Test task routing
from app.services.task_routing import TaskRouter
router = TaskRouter(db)
priority = await router.calculate_task_priority(task, tenant, project)

# Test annotator search
annotators = await router.find_available_annotators(
    required_skills=['object_detection'],
    min_accuracy=0.85
)
```

## Production Deployment

For production:

1. **Use separate Redis instances** for queue, cache, Celery
2. **Scale Celery workers** horizontally
3. **Configure CORS** properly (not `*`)
4. **Add authentication** to WebSocket connections
5. **Monitor queue depth** and auto-scale
6. **Set up alerting** for failed assignments

See `TASK_ROUTING_IMPLEMENTATION.md` for complete documentation.
