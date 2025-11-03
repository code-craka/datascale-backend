"""
Dynamic Pricing Engine

Calculates task and project pricing based on:
- Task type and complexity
- Quality requirements (accuracy SLA)
- Delivery speed (SLA hours)
- Current demand (queue depth)
- Volume discounts

Maintains 40% gross margin:
- Annotator payment: 40%
- QA cost: 12%
- Platform overhead: 10%
- Gross margin: 40%
"""

import logging
from typing import Dict, Any, Optional
from decimal import Decimal
from datetime import datetime
from uuid import UUID
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task, TaskStatus
from app.models.user import User, UserRole
from app.services.redis_queue import redis_queue_manager

logger = logging.getLogger(__name__)


class DynamicPricingEngine:
    """
    Calculates dynamic pricing for tasks and projects based on
    multiple factors including complexity, quality, SLA, and demand.
    """

    # Base costs per task type (USD)
    BASE_COSTS = {
        'image_annotation': Decimal('0.15'),
        'bounding_box': Decimal('0.12'),
        'polygon': Decimal('0.20'),
        'segmentation': Decimal('0.35'),
        'semantic_segmentation': Decimal('0.40'),
        'text_classification': Decimal('0.08'),
        'text_annotation': Decimal('0.10'),
        'data_validation': Decimal('0.05'),
        'audio_transcription': Decimal('0.25'),
        'video_annotation': Decimal('0.50'),
        'custom': Decimal('0.25'),
    }

    # Quality multipliers (accuracy requirement -> multiplier)
    QUALITY_MULTIPLIERS = {
        98: Decimal('1.8'),
        95: Decimal('1.5'),
        90: Decimal('1.2'),
        85: Decimal('1.0'),
        80: Decimal('0.9'),
        75: Decimal('0.8'),
    }

    # SLA multipliers (hours -> multiplier)
    SLA_MULTIPLIERS = {
        24: Decimal('2.5'),   # 1 day - urgent
        48: Decimal('1.8'),   # 2 days - fast
        72: Decimal('1.3'),   # 3 days - standard
        168: Decimal('1.0'),  # 7 days - normal
        336: Decimal('0.9'),  # 14 days - economy
        672: Decimal('0.8'),  # 28 days - budget
    }

    # Volume discount tiers (task count -> discount %)
    VOLUME_DISCOUNTS = {
        10000: Decimal('0.15'),  # 15% off for 10k+ tasks
        5000: Decimal('0.10'),   # 10% off for 5k+ tasks
        1000: Decimal('0.05'),   # 5% off for 1k+ tasks
    }

    # Cost breakdown percentages
    ANNOTATOR_PAYMENT_PERCENT = Decimal('0.40')  # 40% to annotator
    QA_COST_PERCENT = Decimal('0.12')            # 12% for QA
    PLATFORM_COST_PERCENT = Decimal('0.10')      # 10% platform overhead
    GROSS_MARGIN_PERCENT = Decimal('0.40')       # 40% gross margin

    def __init__(self, db: AsyncSession):
        self.db = db

    def _get_quality_multiplier(self, accuracy_requirement: int) -> Decimal:
        """
        Get quality multiplier for accuracy requirement.

        Args:
            accuracy_requirement: Required accuracy percentage (75-98)

        Returns:
            Quality multiplier
        """
        # Find the closest matching tier
        for threshold in sorted(self.QUALITY_MULTIPLIERS.keys(), reverse=True):
            if accuracy_requirement >= threshold:
                return self.QUALITY_MULTIPLIERS[threshold]

        # Default to lowest tier
        return self.QUALITY_MULTIPLIERS[75]

    def _get_sla_multiplier(self, sla_hours: int) -> Decimal:
        """
        Get SLA multiplier for delivery time.

        Args:
            sla_hours: Required delivery time in hours

        Returns:
            SLA multiplier
        """
        # Find the closest matching tier
        for threshold in sorted(self.SLA_MULTIPLIERS.keys()):
            if sla_hours <= threshold:
                return self.SLA_MULTIPLIERS[threshold]

        # Default to normal rate
        return self.SLA_MULTIPLIERS[168]

    async def _calculate_demand_multiplier(self) -> Decimal:
        """
        Calculate demand multiplier based on queue-to-capacity ratio.

        Formula:
        - ratio = queue_depth / active_annotator_count
        - If ratio > 2.0: high demand (1.2x)
        - If ratio > 1.0: moderate demand (1.1x)
        - Otherwise: normal (1.0x)

        Returns:
            Demand multiplier
        """
        try:
            # Get queue depth from Redis
            queue_depth = await redis_queue_manager.get_queue_length()

            # Get active annotator count
            result = await self.db.execute(
                select(func.count(User.id)).where(
                    User.role.in_([UserRole.annotator, UserRole.reviewer]),
                    User.status == 'active'
                )
            )
            active_annotators = result.scalar() or 1  # Avoid division by zero

            # Calculate ratio
            ratio = queue_depth / active_annotators

            # Determine multiplier
            if ratio > 2.0:
                multiplier = Decimal('1.2')  # High demand
                logger.info(f"High demand: ratio={ratio:.2f}, multiplier=1.2x")
            elif ratio > 1.0:
                multiplier = Decimal('1.1')  # Moderate demand
                logger.info(f"Moderate demand: ratio={ratio:.2f}, multiplier=1.1x")
            else:
                multiplier = Decimal('1.0')  # Normal
                logger.debug(f"Normal demand: ratio={ratio:.2f}, multiplier=1.0x")

            return multiplier

        except Exception as e:
            logger.error(f"Failed to calculate demand multiplier: {str(e)}")
            return Decimal('1.0')  # Default to normal

    def _calculate_complexity_multiplier(
        self,
        task_data: Dict[str, Any]
    ) -> Decimal:
        """
        Calculate complexity multiplier based on task characteristics.

        Factors:
        - Image size (larger = more complex)
        - Number of objects to annotate
        - Dense annotation (many small objects)

        Args:
            task_data: Task data dictionary

        Returns:
            Complexity multiplier (0.8 - 2.0)
        """
        multiplier = Decimal('1.0')

        # Image size factor
        image_info = task_data.get('image', {})
        width = image_info.get('width', 0)
        height = image_info.get('height', 0)
        pixels = width * height

        if pixels > 8_000_000:  # > 8MP (e.g., 4K images)
            multiplier *= Decimal('1.5')
        elif pixels > 2_000_000:  # > 2MP (e.g., 1080p)
            multiplier *= Decimal('1.2')

        # Object count factor
        expected_objects = task_data.get('expected_object_count', 0)
        if expected_objects > 50:
            multiplier *= Decimal('1.4')
        elif expected_objects > 20:
            multiplier *= Decimal('1.2')
        elif expected_objects > 10:
            multiplier *= Decimal('1.1')

        # Dense annotation flag
        if task_data.get('dense_annotation', False):
            multiplier *= Decimal('1.3')

        # Cap between 0.8 and 2.0
        multiplier = max(Decimal('0.8'), min(Decimal('2.0'), multiplier))

        return multiplier

    async def calculate_task_price(
        self,
        task_type: str,
        accuracy_requirement: int = 85,
        sla_hours: int = 168,
        task_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Calculate price for a single task.

        Args:
            task_type: Type of task (e.g., 'bounding_box')
            accuracy_requirement: Required accuracy (75-98)
            sla_hours: Delivery time in hours
            task_data: Optional task data for complexity calculation

        Returns:
            Dict with price breakdown
        """
        # Get base cost
        base_cost = self.BASE_COSTS.get(
            task_type,
            self.BASE_COSTS['custom']
        )

        # Get multipliers
        quality_multiplier = self._get_quality_multiplier(accuracy_requirement)
        sla_multiplier = self._get_sla_multiplier(sla_hours)
        demand_multiplier = await self._calculate_demand_multiplier()

        # Calculate complexity multiplier
        complexity_multiplier = Decimal('1.0')
        if task_data:
            complexity_multiplier = self._calculate_complexity_multiplier(task_data)

        # Calculate final price
        final_price = (
            base_cost *
            complexity_multiplier *
            quality_multiplier *
            sla_multiplier *
            demand_multiplier
        )

        # Calculate cost breakdown
        annotator_payment = final_price * self.ANNOTATOR_PAYMENT_PERCENT
        qa_cost = annotator_payment * Decimal('0.30')  # QA is 30% of annotator payment
        platform_cost = final_price * self.PLATFORM_COST_PERCENT
        gross_margin = final_price * self.GROSS_MARGIN_PERCENT

        # Round to 2 decimal places
        final_price = final_price.quantize(Decimal('0.01'))
        annotator_payment = annotator_payment.quantize(Decimal('0.01'))
        qa_cost = qa_cost.quantize(Decimal('0.01'))
        platform_cost = platform_cost.quantize(Decimal('0.01'))
        gross_margin = gross_margin.quantize(Decimal('0.01'))

        logger.info(
            f"Task price calculated: type={task_type}, "
            f"price=${final_price}, quality={accuracy_requirement}%, "
            f"sla={sla_hours}h"
        )

        return {
            'task_type': task_type,
            'final_price': float(final_price),
            'currency': 'USD',
            'breakdown': {
                'base_cost': float(base_cost),
                'complexity_multiplier': float(complexity_multiplier),
                'quality_multiplier': float(quality_multiplier),
                'sla_multiplier': float(sla_multiplier),
                'demand_multiplier': float(demand_multiplier),
            },
            'cost_allocation': {
                'annotator_payment': float(annotator_payment),
                'qa_cost': float(qa_cost),
                'platform_cost': float(platform_cost),
                'gross_margin': float(gross_margin),
            },
            'parameters': {
                'accuracy_requirement': accuracy_requirement,
                'sla_hours': sla_hours,
            }
        }

    async def calculate_project_price(
        self,
        task_type: str,
        task_count: int,
        accuracy_requirement: int = 85,
        sla_hours: int = 168,
        sample_task_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Calculate price for a project with volume discounts.

        Args:
            task_type: Type of tasks
            task_count: Number of tasks in project
            accuracy_requirement: Required accuracy
            sla_hours: Delivery time
            sample_task_data: Sample task data for complexity estimation

        Returns:
            Dict with project pricing breakdown
        """
        # Calculate per-task price
        task_price_result = await self.calculate_task_price(
            task_type=task_type,
            accuracy_requirement=accuracy_requirement,
            sla_hours=sla_hours,
            task_data=sample_task_data
        )

        per_task_price = Decimal(str(task_price_result['final_price']))

        # Calculate subtotal before discount
        subtotal = per_task_price * task_count

        # Determine volume discount
        discount_percent = Decimal('0')
        for threshold in sorted(self.VOLUME_DISCOUNTS.keys(), reverse=True):
            if task_count >= threshold:
                discount_percent = self.VOLUME_DISCOUNTS[threshold]
                break

        # Apply discount
        discount_amount = subtotal * discount_percent
        final_total = subtotal - discount_amount

        # Round amounts
        subtotal = subtotal.quantize(Decimal('0.01'))
        discount_amount = discount_amount.quantize(Decimal('0.01'))
        final_total = final_total.quantize(Decimal('0.01'))

        logger.info(
            f"Project price calculated: tasks={task_count}, "
            f"total=${final_total}, discount={discount_percent * 100}%"
        )

        return {
            'task_count': task_count,
            'per_task_price': float(per_task_price),
            'subtotal': float(subtotal),
            'volume_discount': {
                'percent': float(discount_percent * 100),
                'amount': float(discount_amount),
            },
            'final_total': float(final_total),
            'currency': 'USD',
            'task_pricing': task_price_result,
        }

    async def estimate_annotator_earnings(
        self,
        task_price: Decimal,
        quality_bonus: Decimal = Decimal('0')
    ) -> Dict[str, Any]:
        """
        Estimate annotator earnings for a task.

        Args:
            task_price: Final task price
            quality_bonus: Optional quality bonus (0-0.20)

        Returns:
            Dict with earnings breakdown
        """
        # Base payment (40% of task price)
        base_payment = task_price * self.ANNOTATOR_PAYMENT_PERCENT

        # Quality bonus (up to 20% of base)
        quality_bonus = min(quality_bonus, Decimal('0.20'))
        bonus_amount = base_payment * quality_bonus

        # Total earnings
        total_earnings = base_payment + bonus_amount

        # Round amounts
        base_payment = base_payment.quantize(Decimal('0.01'))
        bonus_amount = bonus_amount.quantize(Decimal('0.01'))
        total_earnings = total_earnings.quantize(Decimal('0.01'))

        return {
            'base_payment': float(base_payment),
            'quality_bonus': float(bonus_amount),
            'total_earnings': float(total_earnings),
            'currency': 'USD',
        }

    async def get_pricing_estimate_for_task(
        self,
        task_id: UUID
    ) -> Dict[str, Any]:
        """
        Get pricing estimate for an existing task.

        Args:
            task_id: Task UUID

        Returns:
            Price estimate dict
        """
        from app.models.project import Project
        from app.models.tenant import Tenant

        # Fetch task
        result = await self.db.execute(
            select(Task).where(Task.id == task_id)
        )
        task = result.scalar_one_or_none()

        if not task:
            raise ValueError(f"Task {task_id} not found")

        # Fetch project for accuracy requirement
        project_result = await self.db.execute(
            select(Project).where(Project.id == task.project_id)
        )
        project = project_result.scalar_one_or_none()

        # Fetch tenant for SLA
        tenant_result = await self.db.execute(
            select(Tenant).where(Tenant.id == task.tenant_id)
        )
        tenant = tenant_result.scalar_one_or_none()

        # Determine SLA hours
        sla_hours = 168  # Default 7 days
        if task.deadline:
            hours_remaining = (task.deadline - datetime.utcnow()).total_seconds() / 3600
            sla_hours = int(max(24, hours_remaining))
        elif tenant and tenant.sla_hours:
            sla_hours = tenant.sla_hours

        # Calculate price
        accuracy = project.accuracy_requirement if project else 85

        return await self.calculate_task_price(
            task_type=task.task_type,
            accuracy_requirement=accuracy,
            sla_hours=sla_hours,
            task_data=task.task_data
        )
