# Quality Assurance Pipeline Skill

## Purpose
Implement and extend the 4-stage quality assurance pipeline for annotation tasks in the DataScale platform.

## When to Use
- Adding new QA checks
- Implementing QA endpoints
- Processing quality reviews
- Creating audit trails

## QA Pipeline Overview

### Stage 1: Automated QA (80% threshold)
- Completeness checks
- Format validation
- Consistency verification

### Stage 2: Peer Review
- Different annotator reviews work
- Skill-matched reviewers

### Stage 3: Expert Review
- Triggered on disagreement (>15%) or borderline scores (75-85%)

### Stage 4: Consensus Voting
- 3-5 expert opinions
- Majority vote wins

## Service Layer Pattern

### Quality Control Service (app/services/quality_control.py)

```python
from typing import Dict, List, Any
from datetime import datetime
from app.models.annotation import Annotation
from app.models.quality_audit import QualityAudit, QAStage, QAStatus
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

class QualityControlService:
    """Service for quality assurance operations"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def run_automated_qa(
        self,
        annotation: Annotation
    ) -> Dict[str, Any]:
        """
        Run automated QA checks on annotation.

        Returns:
            {
                "passed": bool,
                "overall_score": float,
                "checks": {
                    "completeness": {"score": float, "details": str},
                    "format": {"score": float, "details": str},
                    "consistency": {"score": float, "details": str}
                }
            }
        """
        checks = {}

        # Completeness check
        completeness = await self._check_completeness(annotation)
        checks['completeness'] = completeness

        # Format validation
        format_check = await self._check_format(annotation)
        checks['format'] = format_check

        # Consistency check
        consistency = await self._check_consistency(annotation)
        checks['consistency'] = consistency

        # Calculate overall score
        overall_score = (
            completeness['score'] * 0.4 +
            format_check['score'] * 0.3 +
            consistency['score'] * 0.3
        )

        passed = overall_score >= 0.80

        # Create QA audit record
        audit = QualityAudit(
            annotation_id=annotation.id,
            task_id=annotation.task_id,
            qa_stage=QAStage.AUTOMATED,
            status=QAStatus.PASSED if passed else QAStatus.FAILED,
            score=overall_score,
            feedback={
                "checks": checks,
                "threshold": 0.80
            },
            reviewed_by=None,  # Automated
            reviewed_at=datetime.utcnow()
        )

        self.db.add(audit)
        await self.db.commit()

        return {
            "passed": passed,
            "overall_score": overall_score,
            "checks": checks,
            "audit_id": audit.id
        }

    async def _check_completeness(
        self,
        annotation: Annotation
    ) -> Dict[str, Any]:
        """Check if all required fields are present"""
        data = annotation.annotation_data
        required_fields = self._get_required_fields(annotation.annotation_type)

        missing_fields = []
        for field in required_fields:
            if field not in data or not data[field]:
                missing_fields.append(field)

        score = 1.0 - (len(missing_fields) / len(required_fields))

        return {
            "score": score,
            "details": f"Missing fields: {missing_fields}" if missing_fields else "All required fields present",
            "missing_fields": missing_fields
        }

    async def _check_format(
        self,
        annotation: Annotation
    ) -> Dict[str, Any]:
        """Validate annotation format against schema"""
        data = annotation.annotation_data
        errors = []

        # Validate based on annotation type
        if annotation.annotation_type == "bounding_box":
            errors = self._validate_bounding_box(data)
        elif annotation.annotation_type == "polygon":
            errors = self._validate_polygon(data)
        elif annotation.annotation_type == "segmentation":
            errors = self._validate_segmentation(data)

        score = 1.0 if not errors else max(0.0, 1.0 - (len(errors) * 0.2))

        return {
            "score": score,
            "details": f"Format errors: {errors}" if errors else "Format valid",
            "errors": errors
        }

    async def _check_consistency(
        self,
        annotation: Annotation
    ) -> Dict[str, Any]:
        """Check internal consistency of annotation"""
        data = annotation.annotation_data
        issues = []

        # Check bounding boxes are within image bounds
        if 'image' in data and 'annotations' in data:
            image_w = data['image'].get('width', 0)
            image_h = data['image'].get('height', 0)

            for ann in data['annotations']:
                if 'bbox' in ann:
                    bbox = ann['bbox']
                    if bbox['x'] + bbox['width'] > image_w:
                        issues.append(f"Bbox {ann['id']} exceeds image width")
                    if bbox['y'] + bbox['height'] > image_h:
                        issues.append(f"Bbox {ann['id']} exceeds image height")

        score = 1.0 if not issues else max(0.0, 1.0 - (len(issues) * 0.15))

        return {
            "score": score,
            "details": f"Consistency issues: {issues}" if issues else "Consistent",
            "issues": issues
        }

    def _get_required_fields(self, annotation_type: str) -> List[str]:
        """Get required fields for annotation type"""
        fields_map = {
            "bounding_box": ["annotations", "image"],
            "polygon": ["annotations", "image", "vertices"],
            "segmentation": ["annotations", "image", "mask"],
            "classification": ["label", "confidence"],
            "transcription": ["text", "language"]
        }
        return fields_map.get(annotation_type, [])

    def _validate_bounding_box(self, data: Dict) -> List[str]:
        """Validate bounding box format"""
        errors = []
        if 'annotations' not in data:
            return ["Missing annotations array"]

        for i, ann in enumerate(data['annotations']):
            if 'bbox' not in ann:
                errors.append(f"Annotation {i}: Missing bbox")
                continue

            bbox = ann['bbox']
            required = ['x', 'y', 'width', 'height']
            for field in required:
                if field not in bbox:
                    errors.append(f"Annotation {i}: Missing bbox.{field}")
                elif not isinstance(bbox[field], (int, float)) or bbox[field] < 0:
                    errors.append(f"Annotation {i}: Invalid bbox.{field}")

        return errors

    async def assign_peer_review(
        self,
        annotation: Annotation,
        exclude_user_id: UUID
    ) -> QualityAudit:
        """
        Assign peer review to qualified annotator.

        Args:
            annotation: Annotation to review
            exclude_user_id: Original annotator (to exclude)

        Returns:
            QualityAudit record with assigned reviewer
        """
        from app.models.user import User
        from app.models.task import Task

        # Get task to find required skills
        task = await self.db.get(Task, annotation.task_id)

        # Find qualified peer reviewer
        result = await self.db.execute(
            select(User)
            .where(
                and_(
                    User.id != exclude_user_id,
                    User.role == "annotator",
                    User.skills.contains(task.required_skills),  # JSONB contains
                    User.is_active == True
                )
            )
            .limit(1)
        )
        reviewer = result.scalar_one_or_none()

        if not reviewer:
            raise NoQualifiedReviewerException("No qualified peer reviewer found")

        # Create peer review audit
        audit = QualityAudit(
            annotation_id=annotation.id,
            task_id=annotation.task_id,
            qa_stage=QAStage.PEER_REVIEW,
            status=QAStatus.PENDING,
            assigned_to=reviewer.id,
            assigned_at=datetime.utcnow()
        )

        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(audit)

        return audit

    async def submit_peer_review(
        self,
        audit_id: UUID,
        reviewer_id: UUID,
        score: float,
        feedback: Dict[str, Any]
    ) -> QualityAudit:
        """Submit peer review result"""
        audit = await self.db.get(QualityAudit, audit_id)

        if not audit or audit.qa_stage != QAStage.PEER_REVIEW:
            raise InvalidQAStageException("Invalid peer review audit")

        if audit.assigned_to != reviewer_id:
            raise UnauthorizedReviewException("Not assigned to this reviewer")

        audit.score = score
        audit.feedback = feedback
        audit.reviewed_by = reviewer_id
        audit.reviewed_at = datetime.utcnow()
        audit.status = QAStatus.PASSED if score >= 0.75 else QAStatus.FAILED

        await self.db.commit()
        await self.db.refresh(audit)

        # Check if expert review needed
        if await self._needs_expert_review(audit):
            await self.assign_expert_review(audit.annotation_id)

        return audit

    async def _needs_expert_review(self, peer_audit: QualityAudit) -> bool:
        """Check if expert review is needed"""
        # Get automated QA score
        auto_result = await self.db.execute(
            select(QualityAudit)
            .where(
                and_(
                    QualityAudit.annotation_id == peer_audit.annotation_id,
                    QualityAudit.qa_stage == QAStage.AUTOMATED
                )
            )
        )
        auto_audit = auto_result.scalar_one_or_none()

        if not auto_audit:
            return False

        # Expert review if score disagreement > 15%
        score_diff = abs(auto_audit.score - peer_audit.score)
        if score_diff > 0.15:
            return True

        # Expert review if borderline (75-85%)
        avg_score = (auto_audit.score + peer_audit.score) / 2
        if 0.75 <= avg_score <= 0.85:
            return True

        return False

    async def get_qa_history(
        self,
        annotation_id: UUID
    ) -> List[QualityAudit]:
        """Get complete QA history for annotation"""
        result = await self.db.execute(
            select(QualityAudit)
            .where(QualityAudit.annotation_id == annotation_id)
            .order_by(QualityAudit.created_at)
        )
        return result.scalars().all()
```

## API Endpoint Pattern

```python
from fastapi import APIRouter, Depends, HTTPException
from app.services.quality_control import QualityControlService

router = APIRouter(prefix="/quality", tags=["quality"])

@router.post("/automated-qa/{annotation_id}")
async def run_automated_qa(
    annotation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Run automated QA on annotation"""
    annotation = await db.get(Annotation, annotation_id)
    if not annotation:
        raise ResourceNotFoundException("Annotation")

    qa_service = QualityControlService(db)
    result = await qa_service.run_automated_qa(annotation)

    return result

@router.post("/peer-review/{audit_id}/submit")
async def submit_peer_review(
    audit_id: UUID,
    review: PeerReviewSubmit,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Submit peer review"""
    qa_service = QualityControlService(db)

    audit = await qa_service.submit_peer_review(
        audit_id=audit_id,
        reviewer_id=current_user.id,
        score=review.score,
        feedback=review.feedback
    )

    return audit

@router.get("/history/{annotation_id}")
async def get_qa_history(
    annotation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get QA history for annotation"""
    qa_service = QualityControlService(db)
    history = await qa_service.get_qa_history(annotation_id)

    return history
```

## Celery Task Pattern

```python
from app.workers.celery_app import celery_app
from app.db.session import SessionLocal

@celery_app.task(name="process_automated_qa")
def process_automated_qa(annotation_id: str):
    """Background task for automated QA"""
    db = SessionLocal()
    try:
        annotation = db.query(Annotation).get(annotation_id)
        if not annotation:
            return {"error": "Annotation not found"}

        qa_service = QualityControlService(db)
        result = qa_service.run_automated_qa(annotation)

        # If passed, trigger peer review assignment
        if result['passed']:
            assign_peer_review.delay(annotation_id)

        return result
    finally:
        db.close()

@celery_app.task(name="assign_peer_review")
def assign_peer_review(annotation_id: str):
    """Background task to assign peer review"""
    db = SessionLocal()
    try:
        annotation = db.query(Annotation).get(annotation_id)
        if not annotation:
            return

        qa_service = QualityControlService(db)
        audit = qa_service.assign_peer_review(
            annotation,
            exclude_user_id=annotation.user_id
        )

        # Notify reviewer via WebSocket
        from app.websockets.manager import notify_user
        notify_user(
            audit.assigned_to,
            {
                "type": "peer_review_assigned",
                "audit_id": str(audit.id),
                "annotation_id": annotation_id
            }
        )

        return {"audit_id": str(audit.id)}
    finally:
        db.close()
```

## Custom Validation Functions

### Add New Annotation Type Validation
```python
def _validate_polygon(self, data: Dict) -> List[str]:
    """Validate polygon format"""
    errors = []
    if 'annotations' not in data:
        return ["Missing annotations array"]

    for i, ann in enumerate(data['annotations']):
        if 'vertices' not in ann:
            errors.append(f"Annotation {i}: Missing vertices")
            continue

        vertices = ann['vertices']
        if not isinstance(vertices, list) or len(vertices) < 3:
            errors.append(f"Annotation {i}: Polygon needs at least 3 vertices")

        for j, vertex in enumerate(vertices):
            if not isinstance(vertex, dict) or 'x' not in vertex or 'y' not in vertex:
                errors.append(f"Annotation {i}, vertex {j}: Invalid format")

    return errors
```

## Testing QA Pipeline

```python
import pytest

@pytest.mark.asyncio
async def test_automated_qa_pass(test_db):
    """Test automated QA with valid annotation"""
    annotation = Annotation(
        task_id=uuid4(),
        user_id=uuid4(),
        annotation_type="bounding_box",
        annotation_data={
            "annotations": [
                {
                    "id": "1",
                    "label": "car",
                    "bbox": {"x": 100, "y": 100, "width": 200, "height": 150}
                }
            ],
            "image": {"width": 1920, "height": 1080}
        }
    )
    test_db.add(annotation)
    await test_db.commit()

    qa_service = QualityControlService(test_db)
    result = await qa_service.run_automated_qa(annotation)

    assert result['passed'] == True
    assert result['overall_score'] >= 0.80
```
