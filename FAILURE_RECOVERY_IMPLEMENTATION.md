# Failure Recovery System - Implementation Guide

## Overview

The Failure Recovery System is a comprehensive solution for handling task failures, abandonment, and SLA breaches with automatic recovery mechanisms. This system ensures maximum task completion rates and maintains platform reliability through intelligent failure detection and recovery.

## Status: ✅ COMPLETED

**Implementation Date**: 2025-11-02

## Architecture

### Components

1. **Database Models** (2 new tables)
   - `TaskDraft`: Stores partial/draft work from incomplete tasks
   - `DeadLetterTask`: Queue for tasks requiring manual intervention

2. **Service Layer**
   - `FailureRecoveryService`: Core business logic for all recovery operations
   - Helper functions for metrics calculation

3. **API Layer** (8 endpoints)
   - Task abandonment checking
   - Rework task creation
   - SLA breach monitoring
   - Manual task escalation
   - Dead letter queue management
   - Partial work recovery
   - Metrics and reporting

4. **Background Workers** (3 Celery tasks)
   - Hourly abandonment checks
   - 15-minute SLA breach monitoring
   - Daily stale data cleanup

## Database Schema

### TaskDraft Table

Stores partial work from incomplete or abandoned tasks to enable work resumption.

```sql
CREATE TABLE task_drafts (
    id UUID PRIMARY KEY,
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    draft_data JSONB NOT NULL,           -- Partial annotation data
    completion_percentage INTEGER,        -- 0-100
    time_spent INTEGER,                   -- Seconds
    version INTEGER DEFAULT 1,            -- Draft version number
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_task_drafts_task_id ON task_drafts(task_id);
```

**Draft Data Structure:**
```json
{
  "type": "bounding_box",
  "partial_annotations": [...],
  "completion_percentage": 45,
  "last_updated": "2025-01-15T10:30:00Z",
  "user_notes": "Completed first 10 images"
}
```

### DeadLetterTask Table

Queue for tasks that require manual admin review after repeated failures.

```sql
CREATE TABLE dead_letter_tasks (
    id UUID PRIMARY KEY,
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    failure_reason ENUM(
        'repeated_assignment_failure',
        'max_rework_attempts_exceeded',
        'quality_failure_unrecoverable',
        'sla_breach_critical',
        'annotator_unavailable',
        'technical_error',
        'other'
    ) NOT NULL,
    failure_count INTEGER DEFAULT 1,
    failure_details JSONB,
    status ENUM(
        'pending_review',
        'under_investigation',
        'resolved',
        'archived'
    ) DEFAULT 'pending_review',
    reviewed_by UUID REFERENCES users(id),
    review_notes TEXT,
    resolution_action TEXT,
    first_failed_at TIMESTAMP WITH TIME ZONE,
    last_failed_at TIMESTAMP WITH TIME ZONE,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    resolved_at TIMESTAMP WITH TIME ZONE,
    archived_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_dead_letter_tasks_task_id ON dead_letter_tasks(task_id);
CREATE INDEX idx_dead_letter_tasks_tenant_id ON dead_letter_tasks(tenant_id);
CREATE INDEX idx_dead_letter_tasks_status ON dead_letter_tasks(status);
CREATE INDEX idx_dead_letter_tasks_first_failed_at ON dead_letter_tasks(first_failed_at);
```

**Failure Details Structure:**
```json
{
  "errors": ["No annotators available", "SLA deadline passed"],
  "last_attempted_at": "2025-01-15T10:30:00Z",
  "attempted_annotators": ["uuid1", "uuid2"],
  "rework_count": 3,
  "original_error": "Quality score below threshold"
}
```

## Core Service Functions

### 1. Task Abandonment Detection

**Function**: `handle_task_abandonment(abandonment_threshold_hours=24)`

**Purpose**: Detect and reassign tasks that have been stalled without updates.

**Detection Criteria:**
- Task status: `in_progress` or `assigned`
- No updates (`updated_at`) for > threshold hours
- Not already completed or failed

**Recovery Process:**
1. Find all abandoned tasks
2. For each task:
   - Save partial work to `task_drafts` (if any)
   - Log abandonment event
   - Reset task to `pending` status
   - Increment attempts counter
   - Attempt reassignment to new annotator
   - If max attempts exceeded → move to dead letter queue
3. Send WebSocket notifications to project managers

**Example Response:**
```json
{
  "abandoned_tasks_found": 5,
  "reassigned_successfully": 4,
  "failed_reassignment": ["task-uuid-1"],
  "drafts_saved": ["task-uuid-2", "task-uuid-3"],
  "threshold_hours": 24
}
```

### 2. Quality Failure Handling

**Function**: `handle_quality_failure(task_id, failure_reason, qa_details)`

**Purpose**: Create rework tasks for annotations that failed QA pipeline.

**Process:**
1. Retrieve original task
2. Check rework count (max 3 attempts)
3. If under limit:
   - Create new task with `is_rework: true` flag
   - Copy original task data + QA feedback
   - Increase priority (+2 from original)
   - Assign to **different** annotator (exclude original)
   - Mark original task as `failed`
4. If max attempts exceeded:
   - Move to dead letter queue
   - Mark original as `failed`
   - Log for manual review

**Rework Task Data:**
```json
{
  "is_rework": true,
  "original_task_id": "uuid",
  "rework_count": 2,
  "previous_failure": "Low bounding box accuracy",
  "qa_feedback": {
    "overall_score": 65,
    "issues": ["Missing annotations", "Incorrect labels"]
  }
}
```

### 3. SLA Breach Detection

**Function**: `handle_sla_breach(warning_hours_before=24)`

**Purpose**: Escalate tasks approaching or exceeding SLA deadlines.

**Detection:**
- Tasks with `deadline` field set
- Status: `pending`, `assigned`, or `in_progress`
- Time until deadline ≤ warning threshold

**Actions:**
- **Breached (deadline passed)**:
  - Set priority to 10 (maximum)
  - Send `sla_breach` WebSocket event
  - Log breach for reporting

- **Near deadline (within warning window)**:
  - Increase priority (+5, max 10)
  - Send `sla_warning` WebSocket event

**Example Response:**
```json
{
  "total_at_risk": 12,
  "breached": 2,
  "warned": 10,
  "escalated": 2,
  "warning_threshold_hours": 24
}
```

### 4. Partial Annotation Recovery

**Function**: `recover_partial_annotations(task_id, user_id)`

**Purpose**: Save draft work from incomplete tasks for later resumption.

**Process:**
1. Find latest annotation for task/user
2. Calculate completion percentage:
   - Check for required fields (type, annotations)
   - Estimate based on annotation count
   - Heuristic: 0-100%
3. Create `TaskDraft` record
4. Log save event

**Use Cases:**
- Annotator abandons task mid-work
- System crashes during annotation
- Annotator needs break and wants to save progress

**Draft Retrieval:**
```python
# Get latest draft for task
draft = await recovery_service.get_task_draft(task_id)
if draft:
    # Resume from draft.draft_data
    resume_annotation(draft.draft_data)
```

### 5. Dead Letter Queue Management

**Function**: `_move_to_dead_letter_queue(task, failure_reason, failure_details)`

**Purpose**: Queue tasks that require manual intervention.

**Triggers:**
- Max assignment attempts exceeded
- Max rework attempts exceeded
- Critical SLA breach
- Unrecoverable errors

**Process:**
1. Check if task already in queue
2. If yes: increment failure count, update details
3. If no: create new entry
4. Emit WebSocket notification to admin channel

**Admin Actions:**
- Review failure details
- Investigate root cause
- Take resolution action:
  - Manual task reassignment
  - Client communication
  - Task cancellation
  - Process improvement
- Update status to `resolved` or `archived`

### 6. Stale Data Cleanup

**Function**: `cleanup_stale_data(days_threshold=30)`

**Purpose**: Archive old dead letter tasks and clean up stale drafts.

**Process:**
- Find tasks in `pending_review` status older than threshold
- Update status to `archived`
- Set `archived_at` timestamp
- (Future: Delete old draft versions)

**Schedule**: Daily at 4 AM UTC

## API Endpoints

### 1. Check Abandoned Tasks

```http
POST /api/v1/tasks/recovery/check-abandoned?abandonment_threshold_hours=24
Authorization: Bearer <token>
```

**Response:**
```json
{
  "abandoned_tasks_found": 5,
  "reassigned_successfully": 4,
  "failed_reassignment": ["uuid"],
  "drafts_saved": ["uuid1", "uuid2"],
  "threshold_hours": 24
}
```

**Permissions**: Admin, Project Manager

### 2. Create Rework Task

```http
POST /api/v1/tasks/recovery/rework/{task_id}
Authorization: Bearer <token>
Content-Type: application/json

{
  "task_id": "uuid",
  "failure_reason": "Low quality score",
  "qa_details": {
    "overall_score": 65,
    "issues": ["Missing annotations"]
  }
}
```

**Response:**
```json
{
  "rework_task_id": "new-uuid",
  "original_task_id": "uuid",
  "status": "rework_created",
  "message": "Rework task created and assigned to new annotator",
  "rework_count": 2
}
```

**Permissions**: Admin, Project Manager, QA Reviewer

### 3. Get SLA Breaches

```http
GET /api/v1/tasks/recovery/sla-breaches?warning_hours_before=24
Authorization: Bearer <token>
```

**Response:**
```json
{
  "total_at_risk": 12,
  "breached": 2,
  "warned": 10,
  "escalated": 2,
  "warning_threshold_hours": 24
}
```

**Permissions**: Any authenticated user

### 4. Escalate Task

```http
POST /api/v1/tasks/recovery/escalate/{task_id}
Authorization: Bearer <token>
Content-Type: application/json

{
  "priority": 10,
  "reason": "Critical client deadline"
}
```

**Response:**
```json
{
  "task_id": "uuid",
  "old_priority": 5,
  "new_priority": 10,
  "escalated": true,
  "message": "Task escalated from priority 5 to 10"
}
```

**Permissions**: Admin, Project Manager

### 5. View Dead Letter Queue

```http
GET /api/v1/tasks/recovery/dead-letter?status=pending_review&limit=100
Authorization: Bearer <token>
```

**Response:**
```json
[
  {
    "id": "uuid",
    "task_id": "task-uuid",
    "tenant_id": "tenant-uuid",
    "failure_reason": "max_rework_attempts_exceeded",
    "failure_count": 3,
    "failure_details": {...},
    "status": "pending_review",
    "first_failed_at": "2025-01-15T10:00:00Z",
    "last_failed_at": "2025-01-15T14:30:00Z"
  }
]
```

**Permissions**: Admin (all tenants), Project Manager (own tenant)

### 6. Save Partial Work

```http
POST /api/v1/tasks/recovery/partial-save/{task_id}
Authorization: Bearer <token>
```

**Response:**
```json
{
  "saved": true,
  "draft_id": "draft-uuid",
  "task_id": "task-uuid",
  "message": "Partial work saved successfully"
}
```

**Permissions**: Any user (own drafts), Admin (any draft)

### 7. Get Task Draft

```http
GET /api/v1/tasks/recovery/drafts/{task_id}
Authorization: Bearer <token>
```

**Response:**
```json
{
  "id": "draft-uuid",
  "task_id": "task-uuid",
  "user_id": "user-uuid",
  "draft_data": {...},
  "completion_percentage": 45,
  "time_spent": 1200,
  "version": 1,
  "created_at": "2025-01-15T10:00:00Z"
}
```

### 8. Get Recovery Metrics

```http
GET /api/v1/tasks/recovery/metrics?tenant_id=uuid
Authorization: Bearer <token>
```

**Response:**
```json
{
  "abandonment_rate": 2.5,
  "rework_rate": 5.3,
  "sla_breach_rate": 1.2,
  "recovery_success_rate": 85.7,
  "dead_letter_tasks": 3,
  "period_days": 30,
  "total_tasks_assigned": 1000,
  "total_tasks_completed": 950
}
```

**Permissions**: Admin (all tenants), Others (own tenant)

## Celery Background Tasks

### 1. Check Abandoned Tasks

**Task Name**: `check_abandoned_tasks`
**Schedule**: Every 1 hour (at minute 0)
**Parameters**: `abandonment_threshold_hours=24`

**Configuration:**
```python
'check-abandoned-tasks-hourly': {
    'task': 'check_abandoned_tasks',
    'schedule': crontab(minute=0),
    'kwargs': {'abandonment_threshold_hours': 24}
}
```

### 2. Check SLA Breaches

**Task Name**: `check_sla_breaches`
**Schedule**: Every 15 minutes
**Parameters**: `warning_hours_before=24`

**Configuration:**
```python
'check-sla-breaches-15min': {
    'task': 'check_sla_breaches',
    'schedule': crontab(minute='*/15'),
    'kwargs': {'warning_hours_before': 24}
}
```

### 3. Cleanup Stale Data

**Task Name**: `cleanup_stale_data`
**Schedule**: Daily at 4 AM UTC
**Parameters**: `days_threshold=30`

**Configuration:**
```python
'cleanup-stale-data-daily': {
    'task': 'cleanup_stale_data',
    'schedule': crontab(hour=4, minute=0),
    'kwargs': {'days_threshold': 30}
}
```

### 4. Handle Quality Failure

**Task Name**: `handle_quality_failure_task`
**Trigger**: Event-based (called from QA pipeline)
**Parameters**: `task_id`, `failure_reason`, `qa_details`

**Usage:**
```python
from app.workers.failure_recovery_tasks import handle_quality_failure_task

# Trigger from QA pipeline
handle_quality_failure_task.delay(
    task_id=str(task.id),
    failure_reason="Quality score below threshold",
    qa_details={"overall_score": 65, "issues": [...]}
)
```

## Key Metrics

### Abandonment Rate

**Formula**: `(abandoned_tasks / total_assigned) * 100`

**Target**: < 5%

**Indicates**:
- Annotator engagement issues
- Task complexity problems
- Workload distribution issues

### Rework Rate

**Formula**: `(rework_tasks / total_assigned) * 100`

**Target**: < 10%

**Indicates**:
- Quality control effectiveness
- Training needs
- Task clarity issues

### SLA Breach Rate

**Formula**: `(breached_tasks / completed_tasks) * 100`

**Target**: < 2%

**Indicates**:
- Capacity planning issues
- Priority management effectiveness
- Client expectation alignment

### Recovery Success Rate

**Formula**: `(recovered_tasks_completed / abandoned_tasks) * 100`

**Target**: > 80%

**Indicates**:
- Recovery system effectiveness
- Task reassignment quality
- Annotator pool depth

### Dead Letter Task Count

**Target**: < 1% of total active tasks

**Indicates**:
- System health
- Manual intervention needs
- Process improvement opportunities

## WebSocket Notifications

### Task Reassigned
```json
{
  "event": "task_reassigned",
  "data": {
    "task_id": "uuid",
    "reason": "abandonment",
    "old_assignee": "user-uuid",
    "new_assignee": "user-uuid"
  },
  "room": "tenant_<tenant_id>"
}
```

### SLA Breach
```json
{
  "event": "sla_breach",
  "data": {
    "task_id": "uuid",
    "deadline": "2025-01-15T10:00:00Z",
    "hours_overdue": 2.5,
    "tenant_id": "uuid"
  },
  "room": "tenant_<tenant_id>"
}
```

### SLA Warning
```json
{
  "event": "sla_warning",
  "data": {
    "task_id": "uuid",
    "deadline": "2025-01-15T10:00:00Z",
    "hours_remaining": 12.5,
    "tenant_id": "uuid"
  },
  "room": "tenant_<tenant_id>"
}
```

### Dead Letter Task
```json
{
  "event": "dead_letter_task",
  "data": {
    "task_id": "uuid",
    "tenant_id": "uuid",
    "failure_reason": "max_rework_attempts_exceeded",
    "details": {...}
  },
  "room": "admin"
}
```

## Integration with Existing Systems

### Quality Assurance Pipeline

When a task fails QA after all retry attempts:

```python
from app.workers.failure_recovery_tasks import handle_quality_failure_task

# In QA service after final rejection
if task.attempts >= task.max_attempts:
    handle_quality_failure_task.delay(
        task_id=str(task.id),
        failure_reason="Failed all QA stages",
        qa_details={
            "automated_qa_score": 55,
            "peer_review_score": 60,
            "expert_review_score": 58,
            "final_verdict": "rejected"
        }
    )
```

### Task Routing System

When task assignment fails repeatedly:

```python
from app.services.failure_recovery import FailureRecoveryService

# In task routing after max assignment attempts
if task.attempts >= task.max_attempts:
    recovery_service = FailureRecoveryService(db)
    await recovery_service._move_to_dead_letter_queue(
        task,
        FailureReason.repeated_assignment_failure,
        {"attempted_annotators": attempted_users}
    )
```

### Workforce Management

When annotator becomes inactive/churns:

```python
# Abandonment detection will automatically catch their tasks
# No explicit integration needed - hourly check handles it
```

## Error Handling & Retry Logic

### Celery Task Retries

**Abandonment Checks**:
- Max retries: 3
- Retry countdown: 300 seconds (5 minutes)
- Use case: Database connection issues

**SLA Breach Checks**:
- Max retries: 5
- Retry countdown: 60 seconds (1 minute)
- Use case: Time-critical, shorter retry window

**Cleanup Tasks**:
- Max retries: 3
- Retry countdown: 3600 seconds (1 hour)
- Use case: Non-critical, can wait

**Quality Failure Handling**:
- Max retries: 5
- Retry countdown: 300 seconds (5 minutes)
- Use case: Important but not immediate

### Service-Level Error Handling

All service methods use try-catch blocks and log errors:

```python
try:
    # Recovery operation
except Exception as e:
    await audit_logger.log_action(
        action="recovery_failed",
        details={"error": str(e)}
    )
    raise  # Re-raise for Celery retry
```

## Testing Recommendations

### Unit Tests

```python
# Test abandonment detection
async def test_abandonment_detection():
    # Create task with old updated_at
    # Run handle_task_abandonment
    # Assert task reassigned

# Test quality failure handling
async def test_quality_failure_max_attempts():
    # Create task with attempts = max_attempts
    # Run handle_quality_failure
    # Assert moved to dead letter queue

# Test SLA breach detection
async def test_sla_breach_escalation():
    # Create task with deadline in past
    # Run handle_sla_breach
    # Assert priority increased to 10
```

### Integration Tests

```python
# Test full recovery workflow
async def test_full_abandonment_recovery():
    # Create task, assign to user
    # Set updated_at to 25 hours ago
    # Run Celery task
    # Verify reassignment
    # Verify WebSocket notification sent
```

### Load Tests

- Simulate 1000 abandoned tasks
- Measure recovery time
- Check database query performance
- Monitor memory usage during cleanup

## Performance Considerations

### Database Queries

**Optimization**: All recovery queries use indexes

```sql
-- Abandonment check uses index on updated_at
CREATE INDEX idx_tasks_updated_at ON tasks(updated_at);

-- SLA check uses index on deadline
CREATE INDEX idx_tasks_deadline ON tasks(deadline);

-- Dead letter queries use multiple indexes
CREATE INDEX idx_dead_letter_tasks_status ON dead_letter_tasks(status);
CREATE INDEX idx_dead_letter_tasks_first_failed_at ON dead_letter_tasks(first_failed_at);
```

### Batch Processing

Large-scale operations process in batches:
- Max 1000 tasks per check
- Commit after each task (avoid large transactions)
- Use async processing for parallelization

### Caching

Metrics calculations cache results for 5 minutes:
```python
# Cache in Redis with TTL
cache_key = f"recovery_metrics:{tenant_id}"
cached = await redis.get(cache_key)
if cached:
    return json.loads(cached)

# Calculate and cache
metrics = await calculate_metrics()
await redis.setex(cache_key, 300, json.dumps(metrics))
```

## Monitoring & Alerts

### Key Alerts

1. **High Abandonment Rate** (> 10%)
   - Alert: Slack/Email to ops team
   - Check: Hourly

2. **Dead Letter Queue Growing** (> 50 tasks)
   - Alert: PagerDuty to admin
   - Check: Every 15 minutes

3. **SLA Breach Spike** (> 5 in 1 hour)
   - Alert: Slack to project managers
   - Check: Real-time

4. **Recovery Task Failures**
   - Alert: Email to dev team
   - Check: On failure

### Metrics Dashboard

Track in admin analytics:
- Abandonment rate trend (30-day)
- Rework rate by task type
- SLA compliance by tenant
- Dead letter queue size
- Recovery success rate

## Future Enhancements

### Phase 1 (Current Implementation)
- ✅ Basic abandonment detection
- ✅ Quality failure rework
- ✅ SLA breach escalation
- ✅ Dead letter queue
- ✅ Partial work recovery

### Phase 2 (Planned)
- Predictive abandonment detection (ML model)
- Smart annotator selection for rework
- Dynamic SLA adjustment based on load
- Automated root cause analysis
- Self-healing workflows

### Phase 3 (Future)
- Advanced analytics and forecasting
- Automated capacity planning
- Intelligent task repricing on rework
- Client self-service recovery tools
- Integration with external monitoring (DataDog)

## File Structure

```
app/
├── models/
│   ├── task_draft.py              # TaskDraft model
│   └── dead_letter_task.py        # DeadLetterTask model
├── services/
│   └── failure_recovery.py        # Core recovery service (750 lines)
├── api/v1/
│   └── failure_recovery.py        # 8 API endpoints (400 lines)
├── schemas/
│   └── failure_recovery.py        # Pydantic schemas (150 lines)
└── workers/
    └── failure_recovery_tasks.py  # 4 Celery tasks (200 lines)

alembic/versions/
└── 001_add_failure_recovery_tables.py  # Database migration

docs/
└── FAILURE_RECOVERY_IMPLEMENTATION.md  # This file
```

## Quick Start Guide

### 1. Run Database Migration

```bash
# Apply migration
alembic upgrade head

# Verify tables created
psql $DATABASE_URL -c "\dt task_drafts"
psql $DATABASE_URL -c "\dt dead_letter_tasks"
```

### 2. Start Celery Workers

```bash
# Terminal 1: Start worker
celery -A app.workers.celery_app worker --loglevel=info

# Terminal 2: Start beat scheduler
celery -A app.workers.celery_app beat --loglevel=info
```

### 3. Test API Endpoints

```bash
# Check abandoned tasks
curl -X POST http://localhost:8000/api/v1/tasks/recovery/check-abandoned \
  -H "Authorization: Bearer $TOKEN"

# View recovery metrics
curl http://localhost:8000/api/v1/tasks/recovery/metrics \
  -H "Authorization: Bearer $TOKEN"

# View dead letter queue
curl http://localhost:8000/api/v1/tasks/recovery/dead-letter \
  -H "Authorization: Bearer $TOKEN"
```

### 4. Monitor Celery Tasks

```bash
# View scheduled tasks
celery -A app.workers.celery_app inspect scheduled

# View active tasks
celery -A app.workers.celery_app inspect active

# Manual trigger (testing)
celery -A app.workers.celery_app call check_abandoned_tasks
```

## Support & Troubleshooting

### Common Issues

**Issue**: Tasks not being detected as abandoned
- Check `updated_at` timestamps on tasks
- Verify threshold parameter (default: 24 hours)
- Check Celery beat scheduler is running

**Issue**: Rework tasks not assigning to different annotator
- Verify annotator pool has available users
- Check skill matching requirements
- Review exclusion logic in assignment

**Issue**: Dead letter queue growing
- Review failure reasons
- Check annotator availability
- Investigate task complexity issues

**Issue**: High memory usage during cleanup
- Reduce batch size
- Increase cleanup threshold (default: 30 days)
- Run cleanup more frequently

### Debug Mode

Enable detailed logging:
```python
# In config.py
LOG_LEVEL = "DEBUG"

# View recovery service logs
tail -f logs/failure_recovery.log
```

## Conclusion

The Failure Recovery System provides comprehensive handling of task failures with:
- Automatic detection and recovery
- Manual intervention tools
- Complete audit trail
- Real-time notifications
- Performance metrics

This ensures maximum task completion rates and maintains platform reliability even under adverse conditions.

---

**Version**: 1.0.0
**Last Updated**: 2025-11-02
**Status**: Production Ready ✅
