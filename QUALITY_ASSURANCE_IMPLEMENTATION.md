## Quality Assurance Pipeline - Complete Guide

This document describes the 4-stage quality assurance system implemented for the DataScale annotation platform.

## Overview

The QA pipeline ensures high-quality annotations through a multi-stage validation process:

1. **Automated QA** - Fast automated checks (completeness, format, consistency)
2. **Peer Review** - Different annotator reviews the work
3. **Expert Review** - Triggered when peer reviews disagree or scores are borderline
4. **Consensus Voting** - Multiple experts vote on difficult cases

## Architecture Components

### 1. Quality Assurance Engine (`app/services/quality_control.py`)

Core QA business logic with 4-stage pipeline implementation.

**Key Thresholds:**
```python
AUTOMATED_QA_PASS_THRESHOLD = 80.0  # Must score >= 80% to pass
PEER_REVIEW_DISAGREEMENT_THRESHOLD = 15.0  # >15% triggers expert review
BORDERLINE_SCORE_MIN = 75.0  # Borderline range
BORDERLINE_SCORE_MAX = 85.0
```

### 2. Database Models

**Annotation Model** (`app/models/annotation.py`):
- `annotation_data` (JSONB): Full annotation in flexible JSON format
- `reviewed_by` (UUID): Peer/expert reviewer
- `review_status` (String): Current review status
- `review_notes` (Text): Reviewer feedback

**QualityAudit Model** (`app/models/quality_audit.py`):
- `audit_type` (Enum): automated, peer_review, expert_review, consensus
- `completeness_score`, `consistency_score`, `overall_score` (Decimal)
- `passed` (Boolean): Pass/fail result
- `issues` (JSONB): List of issues found
- `feedback` (Text): Human-readable feedback

### 3. API Endpoints (`app/api/v1/quality.py`)

#### POST `/api/v1/quality/annotations/{annotation_id}/automated-qa`

Run automated QA check synchronously.

**Response:**
```json
{
  "annotation_id": "uuid",
  "audit_type": "automated",
  "scores": {
    "completeness": 100.0,
    "format": 95.0,
    "consistency": 90.0,
    "overall": 94.0
  },
  "passed": true,
  "issues": [],
  "feedback": "Excellent work! Overall quality score: 94.00%",
  "next_stage": "peer_review"
}
```

#### POST `/api/v1/quality/annotations/{annotation_id}/automated-qa-async`

Trigger automated QA asynchronously via Celery (for batch processing).

**Response:**
```json
{
  "annotation_id": "uuid",
  "status": "queued",
  "message": "Automated QA check has been queued for processing"
}
```

#### POST `/api/v1/quality/annotations/{annotation_id}/peer-review`

Assign annotation to peer reviewer.

**Request:**
```json
{
  "exclude_user_id": "original_annotator_uuid"  // Optional
}
```

**Response:**
```json
{
  "annotation_id": "uuid",
  "peer_reviewer_id": "reviewer_uuid",
  "peer_reviewer_email": "reviewer@example.com",
  "status": "assigned",
  "message": "Peer review assigned to reviewer@example.com"
}
```

#### GET `/api/v1/quality/annotations/{annotation_id}/expert-review-check`

Check if expert review is required.

**Response:**
```json
{
  "annotation_id": "uuid",
  "expert_review_required": true,
  "reason": "Peer reviews disagree by 18.50%",
  "peer_review_count": 2
}
```

#### POST `/api/v1/quality/annotations/{annotation_id}/consensus-voting`

Run consensus voting (requires expert reviews completed).

**Request:**
```json
{
  "num_experts": 3  // Number of expert opinions (2-5)
}
```

**Response (Complete):**
```json
{
  "annotation_id": "uuid",
  "status": "complete",
  "consensus_passed": true,
  "votes": {
    "passed": 2,
    "failed": 1
  },
  "average_score": 82.5,
  "expert_reviews": 3,
  "next_stage": "approved"
}
```

**Response (Pending):**
```json
{
  "annotation_id": "uuid",
  "status": "pending",
  "message": "Waiting for 1 more expert reviews",
  "expert_reviews": 2
}
```

#### GET `/api/v1/quality/annotations/{annotation_id}/qa-status`

Get current QA status and complete history.

**Response:**
```json
{
  "annotation_id": "uuid",
  "current_stage": "peer_review",
  "review_status": "peer_review_assigned",
  "audit_history": [
    {
      "audit_type": "automated",
      "overall_score": 85.0,
      "passed": true,
      "created_at": "2025-11-02T12:00:00Z"
    },
    {
      "audit_type": "peer_review",
      "overall_score": 88.0,
      "passed": true,
      "created_at": "2025-11-02T14:00:00Z"
    }
  ],
  "total_audits": 2
}
```

#### POST `/api/v1/quality/quality-audits`

Create manual quality audit (for reviewers).

**Request:**
```json
{
  "annotation_id": "uuid",
  "audit_type": "peer_review",  // or "expert_review"
  "overall_score": 85.5,
  "passed": true,
  "feedback": "Good work, minor improvements needed",
  "issues": ["Missing label on annotation 3"]
}
```

## Stage 1: Automated QA

### Checks Performed

**1. Completeness Check (40% weight)**
- All required fields present (`type`, `annotations`, `image`)
- Fields are not empty
- Arrays/objects have content

**2. Format Validation (30% weight)**
- Pydantic schema validation
- Correct data types
- Valid field values (e.g., confidence 0-1)

**3. Consistency Check (30% weight)**
- Bounding boxes within image bounds
- Logical consistency
- No overlapping/conflicting data

### Annotation Data Schema

Expected JSONB structure:
```json
{
  "type": "bounding_box",
  "annotations": [
    {
      "id": "ann_1",
      "label": "car",
      "bbox": {
        "x": 100,
        "y": 150,
        "width": 200,
        "height": 150
      },
      "confidence": 0.95,
      "attributes": {
        "color": "red",
        "make": "Toyota"
      }
    }
  ],
  "image": {
    "url": "s3://bucket/image.jpg",
    "width": 1920,
    "height": 1080
  },
  "version": 1,
  "time_spent_seconds": 145
}
```

### Score Calculation

```python
overall_score = (
    completeness_score * 0.4 +  # 40%
    format_score * 0.3 +          # 30%
    consistency_score * 0.3       # 30%
)

# Pass if overall_score >= 80.0
```

### Example Issues

```json
{
  "issues": [
    "Required field 'annotations' is empty",
    "Annotation 0: Missing label",
    "Annotation 2: Bounding box out of image bounds",
    "Format error in 'annotations.0.bbox': Invalid type"
  ]
}
```

### Auto-Progression

If automated QA **passes**:
- Task.review_stage → `peer_review`
- Peer reviewer automatically assigned

If automated QA **fails**:
- Task.review_stage → `rejected`
- Task.status → `failed`
- Annotator receives feedback

## Stage 2: Peer Review

### Assignment Logic

1. Query annotators with:
   - Same skills as original annotator
   - Different from original annotator
   - Active status
   - Role: annotator or reviewer

2. Order by rating (highest first)

3. Assign to first available

### Workflow

```python
# After automated QA passes
qa_engine = QualityAssuranceEngine(db)
peer_reviewer = await qa_engine.peer_review_assignment(
    annotation_id,
    exclude_user_id=original_annotator_id
)

# Peer reviewer manually reviews and submits audit
# POST /api/v1/quality/quality-audits
{
  "annotation_id": "uuid",
  "audit_type": "peer_review",
  "overall_score": 88.0,
  "passed": true,
  "feedback": "Excellent work, all annotations accurate"
}
```

## Stage 3: Expert Review

### Trigger Conditions

Expert review required when:

**Condition 1: Peer reviews disagree**
```python
score_difference = abs(peer1_score - peer2_score)
if score_difference > 15.0:
    trigger_expert_review()
```

**Condition 2: Borderline score**
```python
avg_score = (peer1_score + peer2_score) / 2
if 75.0 <= avg_score <= 85.0:
    trigger_expert_review()
```

### Expert Review Process

1. System detects disagreement/borderline score
2. Annotation flagged for expert review
3. Expert annotators (higher rating) assigned
4. Experts submit their audits

```python
# Check if expert review needed
required = await qa_engine.expert_review_required(annotation_id)

# Expert submits review
# POST /api/v1/quality/quality-audits
{
  "annotation_id": "uuid",
  "audit_type": "expert_review",
  "overall_score": 82.0,
  "passed": true,
  "feedback": "Annotation meets quality standards"
}
```

## Stage 4: Consensus Voting

### Voting Logic

1. Collect N expert opinions (default: 3)
2. Count passed vs failed votes
3. Majority wins

```python
# Example: 3 experts vote
Expert 1: passed=True  (score: 85)
Expert 2: passed=True  (score: 80)
Expert 3: passed=False (score: 72)

# Majority: 2 passed, 1 failed
consensus_passed = True
average_score = 79.0
```

### Consensus Decision

```python
consensus_result = await qa_engine.consensus_voting(
    annotation_id,
    num_experts=3
)

if consensus_result['status'] == 'complete':
    if consensus_result['consensus_passed']:
        # Task approved
        task.review_stage = ReviewStage.approved
        task.status = TaskStatus.completed
    else:
        # Task rejected
        task.review_stage = ReviewStage.rejected
        task.status = TaskStatus.failed
```

## Celery Background Worker

### Automated QA Worker

```python
@celery_app.task(name="run_quality_check")
def run_quality_check(annotation_id: str):
    """
    Runs automated QA and assigns peer review if passed.
    """
    qa_engine = QualityAssuranceEngine(db)

    # Run automated QA
    result = await qa_engine.automated_qa_check(annotation_id)

    # If passed, auto-assign peer reviewer
    if result['passed']:
        peer = await qa_engine.peer_review_assignment(annotation_id)

        # Send WebSocket notification
        if peer:
            await notify_quality_check_complete(
                annotation_id,
                peer.id,
                result
            )
```

### Triggering QA

```python
# Synchronous (immediate result)
POST /api/v1/quality/annotations/{id}/automated-qa

# Asynchronous (background worker)
POST /api/v1/quality/annotations/{id}/automated-qa-async
```

## Audit Logging

All QA actions are logged for compliance and tracking.

### Logged Events

```python
# Automated QA
await audit_logger.log_quality_check(
    annotation_id=annotation_id,
    audit_type="automated",
    result=qa_result,
    user_id=None  # System action
)

# Peer review assignment
await audit_logger.log_peer_review_assignment(
    annotation_id=annotation_id,
    peer_reviewer_id=peer.id
)

# Consensus decision
await audit_logger.log_consensus_decision(
    annotation_id=annotation_id,
    consensus_result=result
)
```

### Audit Log Schema

```json
{
  "id": "uuid",
  "tenant_id": "uuid",
  "user_id": "uuid",
  "action": "quality_check_automated",
  "resource_type": "annotation",
  "resource_id": "annotation_uuid",
  "new_values": {
    "scores": {...},
    "passed": true
  },
  "metadata": {
    "audit_type": "automated",
    "timestamp": "2025-11-02T12:00:00Z"
  },
  "created_at": "2025-11-02T12:00:00Z"
}
```

## Complete Workflow Example

### Scenario: Image Annotation QA

```python
# 1. Annotator submits annotation
POST /api/v1/annotations
{
  "task_id": "task_uuid",
  "annotation_data": {
    "type": "bounding_box",
    "annotations": [
      {
        "id": "ann_1",
        "label": "person",
        "bbox": {"x": 50, "y": 100, "width": 150, "height": 300}
      }
    ],
    "image": {"url": "s3://...", "width": 1920, "height": 1080}
  }
}
# Response: annotation_id = "ann_uuid"

# 2. Trigger automated QA
POST /api/v1/quality/annotations/ann_uuid/automated-qa
# Response:
{
  "passed": true,
  "scores": {"overall": 92.0},
  "next_stage": "peer_review"
}

# 3. System auto-assigns peer reviewer
# Peer reviewer gets WebSocket notification
# Peer reviews and submits:
POST /api/v1/quality/quality-audits
{
  "annotation_id": "ann_uuid",
  "audit_type": "peer_review",
  "overall_score": 88.0,
  "passed": true
}

# 4. Get another peer review
# Second peer scores: 72.0 (passed: false)

# 5. System detects disagreement (88 - 72 = 16% > 15%)
GET /api/v1/quality/annotations/ann_uuid/expert-review-check
# Response: {"expert_review_required": true}

# 6. Three experts review
# Expert 1: 85 (passed)
# Expert 2: 80 (passed)
# Expert 3: 75 (passed)

# 7. Consensus voting
POST /api/v1/quality/annotations/ann_uuid/consensus-voting
{
  "num_experts": 3
}
# Response:
{
  "consensus_passed": true,
  "votes": {"passed": 3, "failed": 0},
  "average_score": 80.0,
  "next_stage": "approved"
}

# Task is now approved and marked as completed!
```

## Testing

### Unit Tests

```python
# Test automated QA
async def test_automated_qa_pass():
    annotation_data = {
        "type": "bounding_box",
        "annotations": [...],
        "image": {...}
    }
    result = await qa_engine.automated_qa_check(annotation_id)
    assert result['passed'] == True
    assert result['scores']['overall'] >= 80.0

# Test peer review disagreement
async def test_expert_review_triggered():
    # Create two peer reviews with >15% difference
    required = await qa_engine.expert_review_required(annotation_id)
    assert required == True

# Test consensus voting
async def test_consensus_majority():
    result = await qa_engine.consensus_voting(annotation_id, num_experts=3)
    assert result['status'] == 'complete'
    assert result['consensus_passed'] in [True, False]
```

### Integration Tests

```bash
# Test complete workflow
pytest tests/test_qa_pipeline.py::test_complete_qa_workflow

# Test each stage
pytest tests/test_qa_pipeline.py::test_automated_qa
pytest tests/test_qa_pipeline.py::test_peer_review
pytest tests/test_qa_pipeline.py::test_expert_review
pytest tests/test_qa_pipeline.py::test_consensus
```

## Performance Considerations

### Database Queries

**Optimizations:**
- Index on `quality_audits.annotation_id`
- Index on `quality_audits.audit_type`
- Index on `quality_audits.created_at`

### Caching

Cache QA rules and thresholds in Redis:
```python
# Cache for 1 hour
await redis.setex(
    "qa:thresholds",
    3600,
    json.dumps(QA_THRESHOLDS)
)
```

### Batch Processing

Process multiple QA checks in parallel:
```python
# Queue 100 annotations for QA
for annotation_id in annotation_ids:
    run_quality_check.delay(str(annotation_id))
```

## Configuration

### Environment Variables

```bash
# QA thresholds (optional, uses defaults if not set)
QA_PASS_THRESHOLD=80.0
QA_DISAGREEMENT_THRESHOLD=15.0
QA_BORDERLINE_MIN=75.0
QA_BORDERLINE_MAX=85.0
```

### Tuning Parameters

In `app/services/quality_control.py`:
```python
class QualityAssuranceEngine:
    # Adjust thresholds
    AUTOMATED_QA_PASS_THRESHOLD = 80.0
    PEER_REVIEW_DISAGREEMENT_THRESHOLD = 15.0
    BORDERLINE_SCORE_MIN = 75.0
    BORDERLINE_SCORE_MAX = 85.0
```

## Monitoring & Reporting

### Quality Metrics

```sql
-- Overall pass rate
SELECT
    COUNT(*) FILTER (WHERE passed = true) * 100.0 / COUNT(*) as pass_rate
FROM quality_audits
WHERE audit_type = 'automated'
AND created_at >= NOW() - INTERVAL '7 days';

-- Average scores by audit type
SELECT
    audit_type,
    AVG(overall_score) as avg_score,
    COUNT(*) as total_audits
FROM quality_audits
GROUP BY audit_type;

-- Expert review trigger rate
SELECT
    COUNT(DISTINCT annotation_id) as expert_reviews_triggered
FROM quality_audits
WHERE audit_type = 'expert_review'
AND created_at >= NOW() - INTERVAL '7 days';
```

### Dashboard Queries

```python
# Get quality metrics for reporting
async def get_quality_metrics(
    db: AsyncSession,
    start_date: datetime,
    end_date: datetime
) -> QualityMetrics:
    # Query quality_audits table
    result = await db.execute(
        select(
            func.count(QualityAudit.id).label('total'),
            func.count(QualityAudit.id).filter(
                QualityAudit.passed == True
            ).label('passed'),
            func.avg(QualityAudit.overall_score).label('avg_score')
        ).where(
            QualityAudit.created_at.between(start_date, end_date)
        )
    )
    # Return metrics
```

## Troubleshooting

### Issue: Automated QA always fails

**Check:**
1. Annotation data format matches schema
2. Required fields are present
3. Image dimensions are valid
4. Bounding boxes within bounds

```python
# Debug mode
logger.setLevel(logging.DEBUG)
result = await qa_engine.automated_qa_check(annotation_id)
print(result['issues'])  # See specific failures
```

### Issue: No peer reviewers available

**Solution:**
1. Create more annotators with matching skills
2. Ensure annotators are active
3. Check skill matching is not too strict

```sql
-- Check available peer reviewers
SELECT COUNT(*)
FROM users
WHERE role IN ('annotator', 'reviewer')
AND status = 'active'
AND skills @> '["bounding_box"]'::jsonb;
```

### Issue: Expert review not triggering

**Check:**
1. At least 2 peer reviews exist
2. Score difference > 15% OR score in 75-85% range

```python
# Check expert review status
required = await qa_engine.expert_review_required(annotation_id)
print(f"Expert review required: {required}")
```

## Summary

The 4-stage QA pipeline provides:

✅ **Automated validation** with 80% pass threshold
✅ **Peer review** for quality assurance
✅ **Expert escalation** for disagreements
✅ **Consensus voting** for difficult cases
✅ **Complete audit trail** for compliance
✅ **Real-time notifications** via WebSocket
✅ **Background processing** via Celery

The system ensures high-quality annotations while minimizing manual review overhead through intelligent automation.

## Files Created

**New Files:**
- `app/services/quality_control.py` (QA engine, ~600 lines)
- `app/services/audit_logger.py` (Audit logging, ~200 lines)
- `app/schemas/quality.py` (Pydantic schemas, ~150 lines)
- `app/api/v1/quality.py` (API endpoints, ~400 lines)
- `QUALITY_ASSURANCE_IMPLEMENTATION.md` (This file)

**Modified Files:**
- `app/workers/tasks.py` (Updated run_quality_check)
- `app/main.py` (Added quality router)

**Total New Lines:** ~1,350 lines of production-ready code
