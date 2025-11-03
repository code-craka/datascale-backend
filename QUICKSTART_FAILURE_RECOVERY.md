# Failure Recovery System - Quick Start Guide

## Overview

The Failure Recovery System automatically handles:
- 🔄 **Abandoned tasks** - Tasks stuck without updates
- ❌ **Quality failures** - Tasks requiring rework
- ⏰ **SLA breaches** - Tasks approaching/exceeding deadlines
- 💾 **Partial work** - Draft annotations from incomplete tasks
- 🚨 **Dead letter queue** - Tasks requiring manual intervention

## 5-Minute Setup

### 1. Database Migration

```bash
# Navigate to project directory
cd /path/to/datascale-backend

# Apply migration
alembic upgrade head

# Verify tables created
psql $DATABASE_URL -c "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename IN ('task_drafts', 'dead_letter_tasks');"
```

**Expected Output**:
```
    tablename
------------------
 task_drafts
 dead_letter_tasks
(2 rows)
```

### 2. Start Background Workers

The system requires Celery workers for automatic recovery.

```bash
# Terminal 1: Start Celery worker
celery -A app.workers.celery_app worker --loglevel=info

# Terminal 2: Start Celery beat (scheduler)
celery -A app.workers.celery_app beat --loglevel=info
```

**Verify Scheduled Tasks**:
```bash
celery -A app.workers.celery_app inspect scheduled
```

You should see:
- `check-abandoned-tasks-hourly`: Every hour
- `check-sla-breaches-15min`: Every 15 minutes
- `cleanup-stale-data-daily`: Daily at 4 AM UTC

### 3. Test API Endpoints

```bash
# Set your auth token
export TOKEN="your-jwt-token-here"

# Test 1: Check for abandoned tasks
curl -X POST "http://localhost:8000/api/v1/tasks/recovery/check-abandoned?abandonment_threshold_hours=24" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json"

# Test 2: View recovery metrics
curl "http://localhost:8000/api/v1/tasks/recovery/metrics" \
  -H "Authorization: Bearer $TOKEN"

# Test 3: Check SLA breaches
curl "http://localhost:8000/api/v1/tasks/recovery/sla-breaches?warning_hours_before=24" \
  -H "Authorization: Bearer $TOKEN"

# Test 4: View dead letter queue
curl "http://localhost:8000/api/v1/tasks/recovery/dead-letter?status=pending_review" \
  -H "Authorization: Bearer $TOKEN"
```

## Common Use Cases

### Use Case 1: Detecting Abandoned Tasks

**Scenario**: Annotators start tasks but don't complete them within 24 hours.

**Automatic Process** (runs hourly):
1. System detects tasks with no updates for 24+ hours
2. Saves partial work to `task_drafts` table
3. Resets task to `pending` status
4. Attempts reassignment to new annotator
5. Sends notification to project manager

**Manual Trigger**:
```bash
# Check immediately (don't wait for hourly schedule)
curl -X POST "http://localhost:8000/api/v1/tasks/recovery/check-abandoned" \
  -H "Authorization: Bearer $TOKEN"
```

**Response**:
```json
{
  "abandoned_tasks_found": 5,
  "reassigned_successfully": 4,
  "failed_reassignment": ["task-uuid"],
  "drafts_saved": ["task-uuid-1", "task-uuid-2"],
  "threshold_hours": 24
}
```

### Use Case 2: Handling Quality Failures

**Scenario**: Task fails all QA stages and needs rework.

**Automatic Process** (triggered from QA pipeline):
```python
# In your QA service
from app.workers.failure_recovery_tasks import handle_quality_failure_task

# After final QA rejection
handle_quality_failure_task.delay(
    task_id=str(task.id),
    failure_reason="Quality score below threshold",
    qa_details={
        "overall_score": 65,
        "issues": ["Missing annotations", "Incorrect labels"]
    }
)
```

**Manual API Call**:
```bash
curl -X POST "http://localhost:8000/api/v1/tasks/recovery/rework/TASK_UUID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "task_id": "TASK_UUID",
    "failure_reason": "Low quality score",
    "qa_details": {
      "overall_score": 65,
      "issues": ["Missing annotations"]
    }
  }'
```

**What Happens**:
- Creates new task with `is_rework: true` flag
- Assigns to **different** annotator (not original)
- Includes QA feedback for improvement
- If max attempts exceeded (3) → moves to dead letter queue

### Use Case 3: SLA Breach Monitoring

**Scenario**: Tasks have deadlines and need escalation if at risk.

**Automatic Process** (runs every 15 minutes):
1. Finds tasks with upcoming deadlines (< 24 hours)
2. Breached tasks: priority → 10, send alert
3. Near-deadline tasks: priority +5, send warning

**Manual Check**:
```bash
curl "http://localhost:8000/api/v1/tasks/recovery/sla-breaches?warning_hours_before=24" \
  -H "Authorization: Bearer $TOKEN"
```

**Response**:
```json
{
  "total_at_risk": 12,
  "breached": 2,
  "warned": 10,
  "escalated": 2,
  "warning_threshold_hours": 24
}
```

**Manual Escalation**:
```bash
# Escalate specific task to highest priority
curl -X POST "http://localhost:8000/api/v1/tasks/recovery/escalate/TASK_UUID" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "priority": 10,
    "reason": "Critical client deadline"
  }'
```

### Use Case 4: Saving Partial Work

**Scenario**: Annotator needs to pause work and resume later.

**Frontend Implementation**:
```javascript
// Save draft button handler
async function saveDraft(taskId) {
  const response = await fetch(
    `http://localhost:8000/api/v1/tasks/recovery/partial-save/${taskId}`,
    {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json'
      }
    }
  );

  const result = await response.json();
  if (result.saved) {
    alert('Work saved! You can resume later.');
  }
}

// Resume from draft
async function resumeTask(taskId) {
  const response = await fetch(
    `http://localhost:8000/api/v1/tasks/recovery/drafts/${taskId}`,
    {
      headers: { 'Authorization': `Bearer ${token}` }
    }
  );

  const draft = await response.json();
  if (draft) {
    // Load draft.draft_data into annotation UI
    loadAnnotationData(draft.draft_data);
  }
}
```

### Use Case 5: Managing Dead Letter Queue

**Scenario**: Tasks that can't be auto-recovered need admin review.

**View Queue**:
```bash
# All pending tasks
curl "http://localhost:8000/api/v1/tasks/recovery/dead-letter?status=pending_review" \
  -H "Authorization: Bearer $TOKEN"

# Specific tenant (admin only)
curl "http://localhost:8000/api/v1/tasks/recovery/dead-letter?tenant_id=TENANT_UUID" \
  -H "Authorization: Bearer $TOKEN"
```

**Admin Workflow**:
1. Review `failure_reason` and `failure_details`
2. Investigate root cause:
   - `repeated_assignment_failure`: No available annotators?
   - `max_rework_attempts_exceeded`: Task too complex?
   - `quality_failure_unrecoverable`: Training issue?
3. Take action:
   - Manually reassign task
   - Contact client about issues
   - Cancel task if necessary
   - Update training materials
4. Mark as `resolved` or `archived`

## Monitoring Recovery Metrics

### Key Metrics Dashboard

```bash
# Get overall platform metrics
curl "http://localhost:8000/api/v1/tasks/recovery/metrics" \
  -H "Authorization: Bearer $TOKEN"
```

**Response**:
```json
{
  "abandonment_rate": 2.5,          // Target: < 5%
  "rework_rate": 5.3,               // Target: < 10%
  "sla_breach_rate": 1.2,           // Target: < 2%
  "recovery_success_rate": 85.7,    // Target: > 80%
  "dead_letter_tasks": 3,           // Target: < 10
  "period_days": 30,
  "total_tasks_assigned": 1000,
  "total_tasks_completed": 950
}
```

### Metric Interpretation

**Abandonment Rate = 2.5%**
- ✅ Good: Below 5% target
- Indicates: High annotator engagement

**Rework Rate = 5.3%**
- ✅ Good: Below 10% target
- Indicates: Quality control is working

**SLA Breach Rate = 1.2%**
- ✅ Excellent: Below 2% target
- Indicates: Good capacity planning

**Recovery Success Rate = 85.7%**
- ✅ Good: Above 80% target
- Indicates: Abandoned tasks are being recovered

**Dead Letter Tasks = 3**
- ✅ Good: Low count
- Action: Review these 3 tasks manually

## WebSocket Notifications

### Frontend Integration

```javascript
import io from 'socket.io-client';

const socket = io('http://localhost:8000/socket.io', {
  auth: { token: jwtToken }
});

// Join tenant room
socket.emit('join', { room: `tenant_${tenantId}` });

// Listen for abandonment events
socket.on('task_reassigned', (data) => {
  console.log('Task reassigned:', data);
  // Update UI, show notification
  showNotification(`Task ${data.task_id} was reassigned due to ${data.reason}`);
});

// Listen for SLA warnings
socket.on('sla_warning', (data) => {
  console.log('SLA warning:', data);
  showWarning(`Task ${data.task_id} deadline in ${data.hours_remaining} hours`);
});

// Listen for SLA breaches
socket.on('sla_breach', (data) => {
  console.log('SLA breach:', data);
  showAlert(`Task ${data.task_id} is ${data.hours_overdue} hours overdue!`);
});

// Admin: listen for dead letter tasks
if (isAdmin) {
  socket.emit('join', { room: 'admin' });
  socket.on('dead_letter_task', (data) => {
    console.log('Dead letter task:', data);
    showAdminAlert(`Task ${data.task_id} needs manual review`);
  });
}
```

## Celery Task Monitoring

### View Scheduled Tasks

```bash
# See what's scheduled
celery -A app.workers.celery_app inspect scheduled

# See active tasks
celery -A app.workers.celery_app inspect active

# See registered tasks
celery -A app.workers.celery_app inspect registered
```

### Manual Task Execution (Testing)

```bash
# Manually trigger abandonment check
celery -A app.workers.celery_app call check_abandoned_tasks

# Manually trigger SLA check
celery -A app.workers.celery_app call check_sla_breaches

# Manually trigger cleanup
celery -A app.workers.celery_app call cleanup_stale_data --kwargs='{"days_threshold": 30}'
```

### View Task Results

```bash
# Check Celery logs
tail -f celery_worker.log

# Check specific task result
celery -A app.workers.celery_app result <task_id>
```

## Troubleshooting

### Issue: No tasks detected as abandoned

**Check**:
```sql
-- Find tasks that should be abandoned
SELECT id, status, updated_at,
       NOW() - updated_at as time_stalled
FROM tasks
WHERE status IN ('in_progress', 'assigned')
  AND updated_at < NOW() - INTERVAL '24 hours';
```

**Solutions**:
- Verify tasks exist with old `updated_at`
- Check Celery beat is running
- Verify threshold parameter (default: 24 hours)

### Issue: Rework tasks assigning to same annotator

**Check**:
```python
# In task_routing.py, verify exclude_user_id is used
await assign_task_to_annotator(
    task_id,
    db,
    exclude_user_id=original_annotator_id  # ← This must be set
)
```

**Solution**: Update `assign_task_to_annotator` to honor exclusion

### Issue: Dead letter queue growing

**Investigate**:
```bash
# Get failure reasons
curl "http://localhost:8000/api/v1/tasks/recovery/dead-letter" \
  -H "Authorization: Bearer $TOKEN" | jq '.[] | {task_id, failure_reason, failure_count}'
```

**Common Causes**:
- `repeated_assignment_failure`: Not enough annotators
- `max_rework_attempts_exceeded`: Tasks too complex
- `sla_breach_critical`: Capacity issues

**Solutions**:
- Onboard more annotators
- Review task complexity
- Adjust SLA expectations
- Increase workforce capacity

### Issue: High memory usage during cleanup

**Check**:
```bash
# Monitor memory during cleanup
watch -n 1 'ps aux | grep celery'
```

**Solutions**:
- Reduce batch size in cleanup
- Run cleanup more frequently
- Increase server memory

## Performance Tips

### Database Optimization

```sql
-- Ensure indexes exist
CREATE INDEX IF NOT EXISTS idx_tasks_updated_at ON tasks(updated_at);
CREATE INDEX IF NOT EXISTS idx_tasks_deadline ON tasks(deadline);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);

-- Analyze query performance
EXPLAIN ANALYZE
SELECT * FROM tasks
WHERE status IN ('in_progress', 'assigned')
  AND updated_at < NOW() - INTERVAL '24 hours';
```

### Redis Caching

Cache metrics to reduce database load:

```python
# In your app
from redis import Redis

redis = Redis.from_url(settings.REDIS_URL)

# Cache metrics for 5 minutes
cache_key = f"recovery_metrics:{tenant_id}"
cached = redis.get(cache_key)
if cached:
    return json.loads(cached)

metrics = await get_failure_recovery_metrics(db, tenant_id)
redis.setex(cache_key, 300, json.dumps(metrics))
```

### Batch Processing

For large-scale operations:

```python
# Process in batches
BATCH_SIZE = 100

async def handle_large_abandonment_check():
    offset = 0
    while True:
        tasks = await get_abandoned_tasks(limit=BATCH_SIZE, offset=offset)
        if not tasks:
            break

        for task in tasks:
            await handle_single_abandonment(task)

        offset += BATCH_SIZE
```

## Next Steps

1. **Monitor Metrics**: Check recovery metrics daily for first week
2. **Tune Thresholds**: Adjust abandonment/SLA thresholds based on data
3. **Review Dead Letter Queue**: Weekly admin review of failed tasks
4. **Train Team**: Educate annotators on draft save feature
5. **Set Up Alerts**: Configure Slack/email alerts for critical metrics

## API Reference

Quick endpoint reference:

| Endpoint | Method | Purpose | Permissions |
|----------|--------|---------|-------------|
| `/tasks/recovery/check-abandoned` | POST | Check abandoned tasks | Admin, PM |
| `/tasks/recovery/rework/{id}` | POST | Create rework task | Admin, PM, QA |
| `/tasks/recovery/sla-breaches` | GET | View SLA risks | Any |
| `/tasks/recovery/escalate/{id}` | POST | Manual escalation | Admin, PM |
| `/tasks/recovery/dead-letter` | GET | View dead letter queue | Admin, PM |
| `/tasks/recovery/partial-save/{id}` | POST | Save draft | Any (own) |
| `/tasks/recovery/drafts/{id}` | GET | Get task draft | Any (tenant) |
| `/tasks/recovery/metrics` | GET | Recovery metrics | Any (tenant) |

## Resources

- **Full Documentation**: `FAILURE_RECOVERY_IMPLEMENTATION.md`
- **API Docs**: http://localhost:8000/api/docs
- **Service Code**: `app/services/failure_recovery.py`
- **API Code**: `app/api/v1/failure_recovery.py`
- **Celery Tasks**: `app/workers/failure_recovery_tasks.py`

## Support

For issues or questions:
1. Check `FAILURE_RECOVERY_IMPLEMENTATION.md` for detailed info
2. Review Celery logs: `tail -f celery_worker.log`
3. Check database: Verify tables and data exist
4. Test endpoints: Use Swagger UI at `/api/docs`

---

**Version**: 1.0.0
**Status**: Production Ready ✅
**Last Updated**: 2025-11-02
