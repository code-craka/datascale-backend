# Workforce Management Implementation Guide

## Overview

The Workforce Management system provides comprehensive tools for managing annotator capacity, performance tracking, task redistribution, and training recommendations. This system ensures optimal workforce utilization and maintains high-quality annotations through continuous monitoring and proactive churn handling.

## Architecture

### Core Components

1. **WorkforceManager Service** (`app/services/workforce.py`)
   - Annotator availability and capacity calculation
   - Performance statistics tracking
   - Churn detection and task redistribution
   - Training recommendation engine
   - Workforce overview analytics

2. **API Endpoints** (`app/api/v1/workforce.py`)
   - 8 REST endpoints for workforce operations
   - Role-based access control (Admin, PM, Annotator)
   - Background task integration for heavy operations

3. **Celery Workers** (`app/workers/tasks.py`)
   - Periodic stats updates (daily)
   - Automatic churn detection (daily)
   - Bulk workforce statistics refresh

4. **Pydantic Schemas** (`app/schemas/workforce.py`)
   - Request/response validation
   - Type safety for all workforce operations

## Key Features

### 1. Annotator Availability

**Find annotators matching specific criteria:**

```python
# POST /api/v1/workforce/available
{
  "required_skills": ["bounding_box", "polygon"],
  "clearance_level": "confidential",
  "min_accuracy": 85.0,
  "limit": 50
}
```

**Filters:**
- **Skills**: JSONB path queries for exact skill matching
- **Clearance Level**: Security clearance requirements
- **Minimum Accuracy**: Performance threshold
- **Capacity**: Only returns annotators with available task slots

**Response includes:**
- Annotator profile (email, skills, clearance, rating, accuracy)
- Real-time capacity info (active tasks, available slots, utilization %)
- Last active timestamp

### 2. Capacity Calculation

**Real-time capacity tracking:**

```python
capacity = {
    'max_capacity': 5,              # Maximum concurrent tasks
    'active_tasks': 2,              # Current active tasks
    'available_capacity': 3,        # Available slots
    'utilization_percent': 40.0,    # Capacity utilization
    'capacity_status': 'available', # 'available', 'optimal', 'full'
    'redis_workload': 2             # Redis cache value
}
```

**Capacity Status:**
- `available`: < 3 active tasks
- `optimal`: 3-4 active tasks (ideal workload)
- `full`: 5 active tasks (maximum)

**Sources:**
- PostgreSQL: Authoritative task assignment data
- Redis: Fast workload cache for routing decisions

### 3. Performance Statistics

**Track annotator performance over time:**

```python
# GET /api/v1/workforce/stats/{annotator_id}?period_days=30
```

**Metrics Calculated:**

1. **Average Accuracy**
   - From quality audits (passed audits only)
   - Last 30 days (configurable)

2. **Completion Rate**
   - (Completed tasks / Total assigned) × 100
   - Measures reliability

3. **Overall Rating** (0-100)
   - Weighted score:
     - Accuracy: 50%
     - Completion rate: 30%
     - Velocity: 20%

4. **Velocity**
   - Tasks completed per hour
   - Based on `time_spent` in annotations

5. **Earnings**
   - 40% of completed task prices
   - Real earnings from payment records

**Rating Scale:**
- 95-100: Excellent
- 90-94: Good
- 85-89: Average
- 80-84: Poor
- <80: Needs improvement

### 4. Task Redistribution (Churn Handling)

**Handle annotator leaving or becoming inactive:**

```python
# POST /api/v1/workforce/reassign-tasks/{annotator_id}
{
  "reason": "inactive"  # or "quit", "suspended"
}
```

**Process:**
1. Mark annotator as `inactive`
2. Get all assigned/in-progress tasks
3. Unassign tasks
4. Clear Redis workload counters
5. Re-enqueue tasks with original priority
6. Return redistribution stats

**Response:**
```python
{
  "annotator_id": "uuid",
  "reason": "inactive",
  "tasks_reassigned": 12,
  "tasks_failed": 0,
  "total_tasks": 12
}
```

**Use Cases:**
- Annotator quits suddenly
- Performance issues (suspension)
- Detected inactivity (7+ days)
- Manual load balancing

### 5. Training Recommendations

**Analyze error patterns and suggest training:**

```python
# GET /api/v1/workforce/training-recommendations/{annotator_id}
```

**Analysis:**
1. **Quality Audits** (last 30 days)
   - Minimum 10 audits required
   - Extract scores by task type
   - Identify error patterns

2. **Weak Task Types**
   - Task types with < 85% average accuracy
   - Minimum 3 samples per type

3. **Common Errors**
   - Frequency analysis of error types
   - Top 5 most common issues

4. **Recommended Actions**
   - Specific training modules
   - Best practice reviews
   - General improvement suggestions

**Example Response:**
```json
{
  "annotator_id": "uuid",
  "training_needed": true,
  "total_audits": 25,
  "weak_task_types": [
    {
      "task_type": "polygon",
      "avg_accuracy": 82.5,
      "sample_size": 8
    }
  ],
  "common_errors": [
    {"error_type": "incomplete_annotation", "frequency": 12},
    {"error_type": "incorrect_label", "frequency": 7}
  ],
  "recommended_actions": [
    "Complete training module for polygon (current accuracy: 82.5%)",
    "Review best practices for avoiding 'incomplete_annotation' errors",
    "General quality improvement training (overall accuracy: 83.2%)"
  ]
}
```

### 6. Inactive Annotator Detection

**Find annotators who haven't logged in recently:**

```python
# POST /api/v1/workforce/detect-inactive
{
  "inactive_days": 7
}
```

**Detection Criteria:**
- No login for N days (default 7)
- Checks `last_login` timestamp
- Identifies annotators with active tasks

**Response includes:**
```python
{
  "annotator_id": "uuid",
  "email": "annotator@example.com",
  "last_login": "2024-01-15T10:30:00Z",
  "days_inactive": 12,
  "active_tasks": 3,
  "should_reassign": true  # Has active tasks
}
```

**Automated Handling:**
- Celery task runs daily at 3 AM UTC
- Auto-reassigns tasks from inactive annotators
- Configurable via `detect_and_handle_churn` task

### 7. Workforce Overview

**High-level workforce health metrics:**

```python
# GET /api/v1/workforce/overview
```

**Metrics:**
```json
{
  "total_annotators": 150,
  "active_annotators": 120,
  "inactive_annotators": 30,
  "total_capacity": 600,          // 120 × 5
  "active_tasks": 240,
  "available_capacity": 360,
  "utilization_percent": 40.0,    // 240/600 × 100
  "avg_accuracy": 88.5,
  "avg_rating": 85.3,
  "timestamp": "2024-01-20T14:30:00Z"
}
```

**Use Cases:**
- Real-time dashboard
- Capacity planning
- Performance monitoring
- Hiring decisions

## API Endpoints

### 1. Find Available Annotators

```http
POST /api/v1/workforce/available
Content-Type: application/json
Authorization: Bearer {token}

{
  "required_skills": ["bounding_box"],
  "clearance_level": "confidential",
  "min_accuracy": 85.0,
  "limit": 100
}
```

**Response:**
```json
{
  "annotators": [
    {
      "id": "uuid",
      "email": "annotator@example.com",
      "skills": ["bounding_box", "polygon"],
      "clearance_level": "confidential",
      "rating": 92.5,
      "avg_accuracy": 89.3,
      "capacity": {
        "max_capacity": 5,
        "active_tasks": 2,
        "available_capacity": 3,
        "utilization_percent": 40.0,
        "capacity_status": "available",
        "redis_workload": 2
      },
      "last_active": "2024-01-20T12:00:00Z"
    }
  ],
  "total_count": 1,
  "filters_applied": {
    "required_skills": ["bounding_box"],
    "clearance_level": "confidential",
    "min_accuracy": 85.0
  }
}
```

**Access:** Admin, Project Manager

### 2. Get Annotator Statistics

```http
GET /api/v1/workforce/stats/{annotator_id}?period_days=30
Authorization: Bearer {token}
```

**Response:**
```json
{
  "annotator_id": "uuid",
  "period_days": 30,
  "avg_accuracy": 88.5,
  "completion_rate": 95.2,
  "rating": 89.7,
  "completed_tasks": 120,
  "total_assigned": 126,
  "velocity": 2.5,
  "earnings": 480.00,
  "updated_at": "2024-01-20T14:30:00Z"
}
```

**Access:** Annotator (own stats), Admin, PM (all stats)

### 3. Update Annotator Statistics

```http
POST /api/v1/workforce/stats/{annotator_id}/update
Content-Type: application/json
Authorization: Bearer {token}

{
  "period_days": 30
}
```

**Triggers background update and returns current stats**

**Access:** Admin, Project Manager

### 4. Reassign Annotator Tasks

```http
POST /api/v1/workforce/reassign-tasks/{annotator_id}
Content-Type: application/json
Authorization: Bearer {token}

{
  "reason": "inactive"
}
```

**Response:**
```json
{
  "annotator_id": "uuid",
  "reason": "inactive",
  "tasks_reassigned": 12,
  "tasks_failed": 0,
  "total_tasks": 12
}
```

**Access:** Admin, Project Manager

### 5. Get Training Recommendations

```http
GET /api/v1/workforce/training-recommendations/{annotator_id}?min_sample_size=10
Authorization: Bearer {token}
```

**Access:** Annotator (own), Admin, PM (all)

### 6. Detect Inactive Annotators

```http
POST /api/v1/workforce/detect-inactive
Content-Type: application/json
Authorization: Bearer {token}

{
  "inactive_days": 7
}
```

**Access:** Admin, Project Manager

### 7. Get Workforce Overview

```http
GET /api/v1/workforce/overview
Authorization: Bearer {token}
```

**Access:** Admin, Project Manager

### 8. Bulk Update Statistics

```http
POST /api/v1/workforce/bulk-update-stats
Content-Type: application/json
Authorization: Bearer {token}

{
  "annotator_ids": ["uuid1", "uuid2"],  // Optional: null = all active
  "period_days": 30
}
```

**Response:**
```json
{
  "updated_count": 120,
  "failed_count": 0,
  "total_annotators": 120,
  "period_days": 30,
  "timestamp": "2024-01-20T14:30:00Z"
}
```

**Access:** Admin only

## Celery Periodic Tasks

### 1. Bulk Stats Update (Daily)

```python
# Runs daily at 2 AM UTC
bulk_update_workforce_stats(period_days=30)
```

**Purpose:**
- Refresh all annotator statistics
- Update ratings and accuracy
- Calculate earnings for billing

**Configuration:**
```python
celery_app.conf.beat_schedule = {
    'bulk-update-workforce-stats-daily': {
        'task': 'bulk_update_workforce_stats',
        'schedule': crontab(hour=2, minute=0),
        'kwargs': {'period_days': 30}
    }
}
```

### 2. Churn Detection (Daily)

```python
# Runs daily at 3 AM UTC
detect_and_handle_churn(inactive_days=7, auto_reassign=True)
```

**Purpose:**
- Detect annotators inactive 7+ days
- Automatically reassign their tasks
- Log churn events

**Configuration:**
```python
celery_app.conf.beat_schedule = {
    'detect-and-handle-churn-daily': {
        'task': 'detect_and_handle_churn',
        'schedule': crontab(hour=3, minute=0),
        'kwargs': {'inactive_days': 7, 'auto_reassign': True}
    }
}
```

## Database Queries

### Skill Matching (JSONB)

```python
# Find annotators with specific skills
from sqlalchemy import func

query = select(User).where(
    func.jsonb_path_exists(
        User.skills,
        f'$[*] ? (@ == "bounding_box")'
    )
)
```

### Capacity Calculation

```python
# Get active task count
result = await db.execute(
    select(func.count(Task.id)).where(
        Task.assigned_to == annotator_id,
        Task.status.in_([TaskStatus.in_progress, TaskStatus.assigned])
    )
)
active_tasks = result.scalar() or 0
```

### Accuracy from Quality Audits

```python
# Calculate average accuracy
result = await db.execute(
    select(func.avg(QualityAudit.overall_score)).where(
        QualityAudit.reviewer_id == annotator_id,
        QualityAudit.created_at >= since_date,
        QualityAudit.status == QAStatus.passed
    )
)
avg_accuracy = result.scalar() or 0.0
```

## Performance Considerations

### Capacity Calculation
- **Redis cache** for fast workload lookup (routing decisions)
- **PostgreSQL** for authoritative task counts (billing, auditing)
- Cache may drift slightly but reconciles during periodic updates

### Statistics Updates
- Expensive queries (aggregations over 30 days)
- Run in **background tasks** via Celery
- **Daily batch updates** at 2 AM UTC (low traffic)
- API returns current cached values immediately

### Churn Detection
- Runs **daily at 3 AM UTC**
- Checks `last_login` timestamps only (fast query)
- Task reassignment is async (doesn't block detection)

## Error Handling

### Task Redistribution Failures

```python
# Individual task failures don't stop the batch
for task in tasks_to_reassign:
    try:
        await router.enqueue_task(task.id)
        reassigned_count += 1
    except Exception as e:
        failed_count += 1
        logger.error(f"Failed to reassign task {task.id}: {str(e)}")
```

### Stats Update Retries

```python
# Celery retry with exponential backoff
@celery_app.task(bind=True, name="update_annotator_stats")
def update_annotator_stats_worker(self, annotator_id, period_days):
    try:
        # Update stats...
    except Exception as e:
        raise self.retry(
            exc=e,
            countdown=600,  # Wait 10 minutes
            max_retries=3
        )
```

## Integration Examples

### 1. Task Assignment with Capacity Check

```python
from app.services.workforce import WorkforceManager
from app.services.task_routing import TaskRouter

workforce_manager = WorkforceManager(db)
router = TaskRouter(db)

# Find available annotators
annotators = await workforce_manager.find_available_annotators(
    required_skills=["bounding_box"],
    min_accuracy=85.0
)

# Assign to best available
if annotators:
    best_annotator = annotators[0]
    await router.assign_task_to_specific_annotator(
        task_id,
        UUID(best_annotator['id'])
    )
```

### 2. Performance Review

```python
# Get stats for performance review
stats = await workforce_manager.update_annotator_stats(
    annotator_id=annotator_id,
    period_days=90  # Last quarter
)

# Check if training needed
if stats['avg_accuracy'] < 85.0:
    recommendations = await workforce_manager.recommend_training(
        annotator_id=annotator_id
    )
    # Send training recommendations...
```

### 3. Capacity Planning

```python
# Get workforce overview
overview = await workforce_manager.get_workforce_overview()

# Check if need to hire
if overview['utilization_percent'] > 80:
    # High utilization - consider hiring
    logger.warning("Workforce utilization at 80%+ - consider hiring")
elif overview['utilization_percent'] < 30:
    # Low utilization - may have excess capacity
    logger.info("Low workforce utilization - current capacity sufficient")
```

### 4. Automatic Churn Handling

```python
# Detect inactive annotators
inactive_list = await workforce_manager.detect_inactive_annotators(
    inactive_days=7
)

# Reassign tasks automatically
for inactive in inactive_list:
    if inactive['should_reassign']:
        result = await workforce_manager.handle_annotator_churn(
            annotator_id=UUID(inactive['annotator_id']),
            reason='inactive'
        )
        logger.info(f"Reassigned {result['tasks_reassigned']} tasks")
```

## Testing

### Unit Tests

```python
import pytest
from app.services.workforce import WorkforceManager

@pytest.mark.asyncio
async def test_capacity_calculation(db_session, sample_annotator):
    workforce = WorkforceManager(db_session)

    capacity = await workforce.calculate_annotator_capacity(
        sample_annotator.id
    )

    assert capacity['max_capacity'] == 5
    assert 0 <= capacity['utilization_percent'] <= 100

@pytest.mark.asyncio
async def test_training_recommendations(db_session, sample_annotator):
    workforce = WorkforceManager(db_session)

    recommendations = await workforce.recommend_training(
        annotator_id=sample_annotator.id,
        min_sample_size=10
    )

    assert 'training_needed' in recommendations
    assert 'recommended_actions' in recommendations
```

### API Tests

```python
def test_find_available_annotators(client, auth_headers):
    response = client.post(
        "/api/v1/workforce/available",
        json={
            "required_skills": ["bounding_box"],
            "min_accuracy": 80.0,
            "limit": 10
        },
        headers=auth_headers
    )

    assert response.status_code == 200
    data = response.json()
    assert 'annotators' in data
    assert data['total_count'] >= 0
```

## Monitoring & Alerts

### Key Metrics to Monitor

1. **Workforce Utilization**
   - Alert if > 85% (capacity constraint)
   - Alert if < 25% (excess capacity)

2. **Average Accuracy**
   - Alert if < 85% (quality issue)
   - Track trends over time

3. **Churn Rate**
   - Monitor inactive annotator count
   - Track task redistribution frequency

4. **Stats Update Failures**
   - Monitor Celery task failures
   - Alert on repeated failures

### Logging

```python
logger.info(f"Found {len(annotators)} available annotators")
logger.warning(f"High utilization: {utilization}%")
logger.error(f"Failed to reassign task {task_id}: {str(e)}")
```

## Best Practices

1. **Capacity Planning**
   - Monitor utilization daily
   - Maintain 60-75% utilization (optimal)
   - Hire when consistently > 80%

2. **Performance Tracking**
   - Update stats daily via Celery
   - Review trends weekly
   - Address training needs promptly

3. **Churn Handling**
   - Detect inactive annotators daily
   - Auto-reassign tasks within 24 hours
   - Track churn patterns for hiring

4. **Training**
   - Review recommendations weekly
   - Provide training modules promptly
   - Track improvement over time

5. **Access Control**
   - Annotators can only view own stats
   - PMs can view team stats
   - Admins have full access

## Troubleshooting

### Issue: Stats Not Updating

**Symptoms:** Annotator stats appear stale

**Solutions:**
1. Check Celery Beat is running: `celery -A app.workers.celery_app inspect active`
2. Manually trigger update: `POST /api/v1/workforce/stats/{id}/update`
3. Check logs for errors: `docker-compose logs -f celery_worker`

### Issue: Capacity Mismatch

**Symptoms:** Redis workload differs from PostgreSQL count

**Solutions:**
1. Capacity calculation uses PostgreSQL (authoritative)
2. Redis is cache for routing speed
3. Periodic updates reconcile differences
4. Check Redis connection if large drift

### Issue: No Available Annotators

**Symptoms:** All annotators at max capacity

**Solutions:**
1. Check workforce overview: `GET /api/v1/workforce/overview`
2. Consider hiring if consistently at capacity
3. Review task deadlines (may need to extend SLAs)
4. Check for inactive annotators with tasks

## Future Enhancements

1. **Predictive Capacity Planning**
   - ML model for demand forecasting
   - Automatic hiring recommendations

2. **Advanced Training Analytics**
   - Skill improvement tracking
   - Training ROI measurement

3. **Load Balancing Optimization**
   - Automatic task redistribution
   - Prevent capacity imbalances

4. **Performance Benchmarking**
   - Compare annotators by task type
   - Identify top performers

5. **Workforce Scheduling**
   - Annotator availability windows
   - Time zone optimization

## Conclusion

The Workforce Management system provides comprehensive tools for maintaining a high-performing annotation workforce. By tracking capacity, performance, and proactively handling churn, the system ensures optimal resource utilization and consistent annotation quality.

Key benefits:
- **Real-time capacity tracking** for optimal task assignment
- **Automated statistics updates** for performance monitoring
- **Proactive churn handling** to prevent task delays
- **Training recommendations** to maintain quality standards
- **Comprehensive analytics** for workforce planning

For questions or issues, check the troubleshooting section or review the API documentation at `/api/docs`.
