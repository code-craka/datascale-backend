# Dynamic Pricing Engine Skill

## Purpose
Calculate dynamic pricing for annotation tasks based on multiple factors including complexity, quality requirements, SLA, and demand.

## When to Use
- Calculating task pricing
- Estimating project costs
- Determining annotator payments
- Analyzing pricing trends

## Pricing Formula

```python
final_price = (
    BASE_COSTS[task_type] *
    complexity_multiplier *
    QUALITY_MULTIPLIERS[accuracy_requirement] *
    SLA_MULTIPLIERS[sla_hours] *
    demand_multiplier *
    (1 - volume_discount)
)

# Cost breakdown (maintain 40% gross margin)
annotator_payment = final_price * 0.40
qa_cost = annotator_payment * 0.30  # 30% of annotator cost for QA
platform_cost = final_price * 0.10
gross_margin = final_price * 0.40
```

## Base Costs by Task Type

```python
BASE_COSTS = {
    "data_validation": 0.05,
    "image_classification": 0.10,
    "bounding_box": 0.15,
    "polygon_annotation": 0.25,
    "semantic_segmentation": 0.35,
    "instance_segmentation": 0.40,
    "keypoint_annotation": 0.20,
    "3d_cuboid": 0.30,
    "video_annotation": 0.50,
    "text_transcription": 0.08,
    "audio_transcription": 0.12
}
```

## Multipliers

### Quality Requirements
```python
QUALITY_MULTIPLIERS = {
    0.75: 0.8,   # 75% accuracy - Basic
    0.85: 1.0,   # 85% accuracy - Standard
    0.90: 1.2,   # 90% accuracy - High
    0.95: 1.5,   # 95% accuracy - Premium
    0.98: 1.8    # 98% accuracy - Expert
}
```

### SLA (Service Level Agreement)
```python
SLA_MULTIPLIERS = {
    24: 2.5,     # 24 hours - Rush
    48: 2.0,     # 48 hours - Expedited
    72: 1.5,     # 72 hours - Fast
    168: 1.2,    # 1 week - Standard
    336: 1.0,    # 2 weeks - Regular
    672: 0.8     # 4 weeks - Economy
}
```

### Volume Discounts
```python
def get_volume_discount(task_count: int) -> float:
    """Calculate volume discount percentage"""
    if task_count >= 10000:
        return 0.15  # 15% off
    elif task_count >= 5000:
        return 0.10  # 10% off
    elif task_count >= 1000:
        return 0.05  # 5% off
    else:
        return 0.0   # No discount
```

## Pricing Service Implementation

```python
from typing import Dict, Any
from decimal import Decimal
from app.models.task import Task
from app.models.project import Project
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

class PricingService:
    """Service for dynamic pricing calculations"""

    BASE_COSTS = {
        "data_validation": Decimal("0.05"),
        "image_classification": Decimal("0.10"),
        "bounding_box": Decimal("0.15"),
        "polygon_annotation": Decimal("0.25"),
        "semantic_segmentation": Decimal("0.35"),
        "instance_segmentation": Decimal("0.40"),
        "keypoint_annotation": Decimal("0.20"),
        "3d_cuboid": Decimal("0.30"),
        "video_annotation": Decimal("0.50"),
        "text_transcription": Decimal("0.08"),
        "audio_transcription": Decimal("0.12")
    }

    QUALITY_MULTIPLIERS = {
        Decimal("0.75"): Decimal("0.8"),
        Decimal("0.85"): Decimal("1.0"),
        Decimal("0.90"): Decimal("1.2"),
        Decimal("0.95"): Decimal("1.5"),
        Decimal("0.98"): Decimal("1.8")
    }

    SLA_MULTIPLIERS = {
        24: Decimal("2.5"),
        48: Decimal("2.0"),
        72: Decimal("1.5"),
        168: Decimal("1.2"),
        336: Decimal("1.0"),
        672: Decimal("0.8")
    }

    def __init__(self, db: AsyncSession):
        self.db = db

    async def calculate_task_price(
        self,
        task: Task,
        project: Project = None
    ) -> Dict[str, Any]:
        """
        Calculate dynamic price for a task.

        Returns:
            {
                "final_price": Decimal,
                "base_cost": Decimal,
                "complexity_multiplier": Decimal,
                "quality_multiplier": Decimal,
                "sla_multiplier": Decimal,
                "demand_multiplier": Decimal,
                "volume_discount": Decimal,
                "breakdown": {
                    "annotator_payment": Decimal,
                    "qa_cost": Decimal,
                    "platform_cost": Decimal,
                    "gross_margin": Decimal
                }
            }
        """
        if not project:
            project = await self.db.get(Project, task.project_id)

        # 1. Base cost
        base_cost = self.BASE_COSTS.get(
            task.task_type,
            Decimal("0.10")
        )

        # 2. Complexity multiplier
        complexity_multiplier = await self._calculate_complexity(task)

        # 3. Quality multiplier
        quality_multiplier = self._get_quality_multiplier(
            project.quality_requirement
        )

        # 4. SLA multiplier
        sla_multiplier = self._get_sla_multiplier(project.sla_hours)

        # 5. Demand multiplier
        demand_multiplier = await self._calculate_demand_multiplier(task)

        # 6. Volume discount
        project_task_count = await self._get_project_task_count(project.id)
        volume_discount = self._get_volume_discount(project_task_count)

        # Calculate final price
        final_price = (
            base_cost *
            complexity_multiplier *
            quality_multiplier *
            sla_multiplier *
            demand_multiplier *
            (Decimal("1.0") - volume_discount)
        )

        # Calculate breakdown (40% gross margin)
        annotator_payment = final_price * Decimal("0.40")
        qa_cost = annotator_payment * Decimal("0.30")
        platform_cost = final_price * Decimal("0.10")
        gross_margin = final_price * Decimal("0.40")

        return {
            "final_price": round(final_price, 2),
            "base_cost": base_cost,
            "complexity_multiplier": complexity_multiplier,
            "quality_multiplier": quality_multiplier,
            "sla_multiplier": sla_multiplier,
            "demand_multiplier": demand_multiplier,
            "volume_discount": volume_discount,
            "breakdown": {
                "annotator_payment": round(annotator_payment, 2),
                "qa_cost": round(qa_cost, 2),
                "platform_cost": round(platform_cost, 2),
                "gross_margin": round(gross_margin, 2)
            }
        }

    async def _calculate_complexity(self, task: Task) -> Decimal:
        """
        Calculate complexity multiplier based on task data.

        Factors:
        - Image size (for image tasks)
        - Number of objects to annotate
        - Annotation density
        - Special requirements (clearance, expertise)
        """
        complexity = Decimal("1.0")

        task_data = task.task_data or {}

        # Image size factor
        if 'image' in task_data:
            image = task_data['image']
            pixels = image.get('width', 0) * image.get('height', 0)

            if pixels > 4_000_000:  # > 4MP
                complexity *= Decimal("1.3")
            elif pixels > 2_000_000:  # > 2MP
                complexity *= Decimal("1.15")

        # Object count factor
        if 'expected_objects' in task_data:
            obj_count = task_data['expected_objects']

            if obj_count > 50:
                complexity *= Decimal("1.5")
            elif obj_count > 20:
                complexity *= Decimal("1.25")
            elif obj_count > 10:
                complexity *= Decimal("1.1")

        # Clearance requirement
        if task.security_clearance_required:
            complexity *= Decimal("1.4")

        # Expertise requirement
        required_skills = task.required_skills or []
        if len(required_skills) > 3:
            complexity *= Decimal("1.2")

        return complexity

    def _get_quality_multiplier(self, quality_requirement: float) -> Decimal:
        """Get quality multiplier for accuracy requirement"""
        quality_req = Decimal(str(quality_requirement))

        # Find closest quality tier
        closest = min(
            self.QUALITY_MULTIPLIERS.keys(),
            key=lambda x: abs(x - quality_req)
        )

        return self.QUALITY_MULTIPLIERS[closest]

    def _get_sla_multiplier(self, sla_hours: int) -> Decimal:
        """Get SLA multiplier"""
        # Find closest SLA tier
        closest = min(
            self.SLA_MULTIPLIERS.keys(),
            key=lambda x: abs(x - sla_hours)
        )

        return self.SLA_MULTIPLIERS[closest]

    async def _calculate_demand_multiplier(self, task: Task) -> Decimal:
        """
        Calculate demand-based pricing.

        Higher multiplier when:
        - Queue is full (high demand)
        - Few available annotators (low supply)
        """
        from app.models.user import User
        from redis import Redis
        from app.config import settings

        # Get queue size
        redis_client = Redis.from_url(settings.REDIS_URL)
        queue_size = redis_client.zcard("task_queue:pending")
        redis_client.close()

        # Get available annotator count
        result = await self.db.execute(
            select(func.count(User.id))
            .where(
                and_(
                    User.role == "annotator",
                    User.is_active == True,
                    User.skills.contains(task.required_skills)
                )
            )
        )
        annotator_count = result.scalar()

        if annotator_count == 0:
            return Decimal("1.0")

        # Calculate demand ratio
        demand_ratio = queue_size / max(annotator_count * 5, 1)  # 5 tasks per annotator

        if demand_ratio > 1.5:
            return Decimal("1.2")  # High demand
        elif demand_ratio > 1.0:
            return Decimal("1.1")  # Moderate demand
        else:
            return Decimal("1.0")  # Normal

    async def _get_project_task_count(self, project_id: UUID) -> int:
        """Get total task count for project"""
        result = await self.db.execute(
            select(func.count(Task.id))
            .where(Task.project_id == project_id)
        )
        return result.scalar()

    def _get_volume_discount(self, task_count: int) -> Decimal:
        """Calculate volume discount"""
        if task_count >= 10000:
            return Decimal("0.15")
        elif task_count >= 5000:
            return Decimal("0.10")
        elif task_count >= 1000:
            return Decimal("0.05")
        else:
            return Decimal("0.0")

    async def calculate_project_price(
        self,
        project_id: UUID
    ) -> Dict[str, Any]:
        """Calculate total price for entire project"""
        project = await self.db.get(Project, project_id)
        if not project:
            raise ResourceNotFoundException("Project")

        # Get all tasks for project
        result = await self.db.execute(
            select(Task).where(Task.project_id == project_id)
        )
        tasks = result.scalars().all()

        total_price = Decimal("0.0")
        task_prices = []

        for task in tasks:
            pricing = await self.calculate_task_price(task, project)
            total_price += pricing['final_price']
            task_prices.append({
                "task_id": str(task.id),
                "price": pricing['final_price']
            })

        # Calculate average breakdown
        avg_annotator = total_price * Decimal("0.40")
        avg_qa = avg_annotator * Decimal("0.30")
        avg_platform = total_price * Decimal("0.10")
        avg_margin = total_price * Decimal("0.40")

        return {
            "project_id": str(project_id),
            "total_price": round(total_price, 2),
            "task_count": len(tasks),
            "average_task_price": round(total_price / len(tasks), 2) if tasks else 0,
            "breakdown": {
                "total_annotator_payments": round(avg_annotator, 2),
                "total_qa_cost": round(avg_qa, 2),
                "total_platform_cost": round(avg_platform, 2),
                "total_gross_margin": round(avg_margin, 2)
            },
            "task_prices": task_prices
        }

    async def calculate_annotator_earnings(
        self,
        annotator_id: UUID,
        start_date: datetime = None,
        end_date: datetime = None
    ) -> Dict[str, Any]:
        """Calculate earnings for annotator"""
        from app.models.task import TaskStatus

        query = select(Task).where(
            and_(
                Task.assigned_to == annotator_id,
                Task.status == TaskStatus.COMPLETED
            )
        )

        if start_date:
            query = query.where(Task.completed_at >= start_date)
        if end_date:
            query = query.where(Task.completed_at <= end_date)

        result = await self.db.execute(query)
        tasks = result.scalars().all()

        total_earnings = Decimal("0.0")
        task_earnings = []

        for task in tasks:
            project = await self.db.get(Project, task.project_id)
            pricing = await self.calculate_task_price(task, project)

            earnings = pricing['breakdown']['annotator_payment']
            total_earnings += earnings

            task_earnings.append({
                "task_id": str(task.id),
                "earnings": earnings,
                "completed_at": task.completed_at.isoformat()
            })

        return {
            "annotator_id": str(annotator_id),
            "period": {
                "start": start_date.isoformat() if start_date else None,
                "end": end_date.isoformat() if end_date else None
            },
            "total_earnings": round(total_earnings, 2),
            "task_count": len(tasks),
            "average_per_task": round(total_earnings / len(tasks), 2) if tasks else 0,
            "task_earnings": task_earnings
        }
```

## API Endpoints

```python
from fastapi import APIRouter, Depends
from datetime import datetime
from typing import Optional

router = APIRouter(prefix="/pricing", tags=["pricing"])

@router.post("/calculate-task")
async def calculate_task_price_endpoint(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Calculate price for a task"""
    task = await db.get(Task, task_id)
    if not task:
        raise ResourceNotFoundException("Task")

    pricing_service = PricingService(db)
    pricing = await pricing_service.calculate_task_price(task)

    return pricing

@router.get("/project/{project_id}")
async def get_project_pricing(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get pricing for entire project"""
    pricing_service = PricingService(db)
    pricing = await pricing_service.calculate_project_price(project_id)

    return pricing

@router.get("/earnings/{annotator_id}")
async def get_annotator_earnings(
    annotator_id: UUID,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Calculate annotator earnings"""
    # Verify permission
    if current_user.role != "admin" and current_user.id != annotator_id:
        raise PermissionDeniedException()

    pricing_service = PricingService(db)
    earnings = await pricing_service.calculate_annotator_earnings(
        annotator_id,
        start_date,
        end_date
    )

    return earnings

@router.get("/rules")
async def get_pricing_rules():
    """Get current pricing rules and multipliers"""
    return {
        "base_costs": PricingService.BASE_COSTS,
        "quality_multipliers": PricingService.QUALITY_MULTIPLIERS,
        "sla_multipliers": PricingService.SLA_MULTIPLIERS,
        "volume_discounts": {
            "1000+": "5%",
            "5000+": "10%",
            "10000+": "15%"
        },
        "margin_breakdown": {
            "annotator_payment": "40%",
            "qa_cost": "12%",
            "platform_cost": "10%",
            "gross_margin": "40%"
        }
    }
```

## Testing Pricing

```python
import pytest
from decimal import Decimal

@pytest.mark.asyncio
async def test_task_pricing_calculation(test_db):
    """Test task price calculation"""
    task = Task(
        task_type="bounding_box",
        task_data={
            "image": {"width": 1920, "height": 1080},
            "expected_objects": 5
        },
        required_skills=["image_annotation"]
    )

    project = Project(
        quality_requirement=0.90,
        sla_hours=72
    )

    test_db.add_all([task, project])
    await test_db.commit()

    pricing_service = PricingService(test_db)
    pricing = await pricing_service.calculate_task_price(task, project)

    # Verify calculations
    assert pricing['base_cost'] == Decimal("0.15")
    assert pricing['quality_multiplier'] == Decimal("1.2")
    assert pricing['sla_multiplier'] == Decimal("1.5")
    assert pricing['final_price'] > 0

    # Verify 40% gross margin
    breakdown = pricing['breakdown']
    assert breakdown['gross_margin'] == pricing['final_price'] * Decimal("0.40")
```
