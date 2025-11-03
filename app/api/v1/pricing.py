"""
Dynamic Pricing API Endpoints

Provides comprehensive pricing calculation for tasks and projects
with support for complexity analysis, volume discounts, and demand-based pricing.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
import logging
from decimal import Decimal

from app.db.session import get_db
from app.models.user import User
from app.models.tenant import Tenant
from app.schemas.pricing import (
    TaskPriceRequest,
    TaskPriceResponse,
    ProjectPriceRequest,
    ProjectPriceResponse,
    AnnotatorEarningsRequest,
    AnnotatorEarningsResponse,
    PricingRulesResponse,
    TaskEstimateRequest,
    PriceComparisonRequest,
    PriceComparisonResponse,
    PriceComparisonItem
)
from app.core.tenant import get_current_tenant
from app.core.exceptions import ValidationException
from app.api.deps import get_current_user
from app.services.pricing import DynamicPricingEngine

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/calculate-task", response_model=TaskPriceResponse)
async def calculate_task_price(
    request: TaskPriceRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Calculate price for a single task.

    Factors considered:
    - Task type (base cost)
    - Complexity (image size, object count, density)
    - Quality requirement (accuracy SLA)
    - Delivery speed (SLA hours)
    - Current demand (queue-to-capacity ratio)

    Returns detailed price breakdown and cost allocation.
    """
    pricing_engine = DynamicPricingEngine(db)

    try:
        result = await pricing_engine.calculate_task_price(
            task_type=request.task_type,
            accuracy_requirement=request.accuracy_requirement,
            sla_hours=request.sla_hours,
            task_data=request.task_data
        )

        logger.info(
            f"Task price calculated for tenant {current_tenant.id}: "
            f"${result['final_price']}"
        )

        return TaskPriceResponse(**result)

    except Exception as e:
        logger.error(f"Failed to calculate task price: {str(e)}", exc_info=True)
        raise ValidationException(f"Price calculation failed: {str(e)}")


@router.post("/calculate-project", response_model=ProjectPriceResponse)
async def calculate_project_price(
    request: ProjectPriceRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Calculate price for a project with multiple tasks.

    Includes volume discounts:
    - 10,000+ tasks: 15% off
    - 5,000+ tasks: 10% off
    - 1,000+ tasks: 5% off

    Returns per-task price, subtotal, discount, and final total.
    """
    pricing_engine = DynamicPricingEngine(db)

    try:
        result = await pricing_engine.calculate_project_price(
            task_type=request.task_type,
            task_count=request.task_count,
            accuracy_requirement=request.accuracy_requirement,
            sla_hours=request.sla_hours,
            sample_task_data=request.sample_task_data
        )

        logger.info(
            f"Project price calculated for tenant {current_tenant.id}: "
            f"{request.task_count} tasks = ${result['final_total']}"
        )

        return ProjectPriceResponse(**result)

    except Exception as e:
        logger.error(f"Failed to calculate project price: {str(e)}", exc_info=True)
        raise ValidationException(f"Price calculation failed: {str(e)}")


@router.post("/annotator-earnings", response_model=AnnotatorEarningsResponse)
async def estimate_annotator_earnings(
    request: AnnotatorEarningsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Estimate annotator earnings for a task.

    Base payment: 40% of task price
    Quality bonus: Up to 20% additional for high-quality work

    Returns base payment, quality bonus, and total earnings.
    """
    pricing_engine = DynamicPricingEngine(db)

    try:
        task_price_decimal = Decimal(str(request.task_price))
        quality_bonus_decimal = Decimal(str(request.quality_bonus))

        result = await pricing_engine.estimate_annotator_earnings(
            task_price=task_price_decimal,
            quality_bonus=quality_bonus_decimal
        )

        return AnnotatorEarningsResponse(**result)

    except Exception as e:
        logger.error(f"Failed to estimate earnings: {str(e)}", exc_info=True)
        raise ValidationException(f"Earnings calculation failed: {str(e)}")


@router.get("/rules", response_model=PricingRulesResponse)
async def get_pricing_rules(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get current pricing rules and multipliers.

    Returns:
    - Base costs per task type
    - Quality and SLA multipliers
    - Volume discount tiers
    - Cost allocation percentages
    - Current demand multiplier
    """
    pricing_engine = DynamicPricingEngine(db)

    try:
        # Get current demand multiplier
        demand_multiplier = await pricing_engine._calculate_demand_multiplier()

        # Convert Decimal to float for response
        base_costs = {k: float(v) for k, v in pricing_engine.BASE_COSTS.items()}
        quality_multipliers = {k: float(v) for k, v in pricing_engine.QUALITY_MULTIPLIERS.items()}
        sla_multipliers = {k: float(v) for k, v in pricing_engine.SLA_MULTIPLIERS.items()}
        volume_discounts = {k: float(v * 100) for k, v in pricing_engine.VOLUME_DISCOUNTS.items()}

        return PricingRulesResponse(
            base_costs=base_costs,
            quality_multipliers=quality_multipliers,
            sla_multipliers=sla_multipliers,
            volume_discounts=volume_discounts,
            cost_allocation={
                'annotator_payment': float(pricing_engine.ANNOTATOR_PAYMENT_PERCENT * 100),
                'qa_cost': float(pricing_engine.QA_COST_PERCENT * 100),
                'platform_cost': float(pricing_engine.PLATFORM_COST_PERCENT * 100),
                'gross_margin': float(pricing_engine.GROSS_MARGIN_PERCENT * 100),
            },
            current_demand_multiplier=float(demand_multiplier)
        )

    except Exception as e:
        logger.error(f"Failed to get pricing rules: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to get pricing rules: {str(e)}")


@router.post("/estimate-task", response_model=TaskPriceResponse)
async def estimate_existing_task(
    request: TaskEstimateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get pricing estimate for an existing task.

    Automatically extracts:
    - Task type
    - Accuracy requirement from project
    - SLA from tenant or task deadline
    - Complexity from task data
    """
    pricing_engine = DynamicPricingEngine(db)

    try:
        task_uuid = UUID(request.task_id)

        result = await pricing_engine.get_pricing_estimate_for_task(task_uuid)

        return TaskPriceResponse(**result)

    except ValueError as e:
        raise ValidationException(str(e))
    except Exception as e:
        logger.error(f"Failed to estimate task price: {str(e)}", exc_info=True)
        raise ValidationException(f"Task price estimation failed: {str(e)}")


@router.post("/compare-prices", response_model=PriceComparisonResponse)
async def compare_prices(
    request: PriceComparisonRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Compare prices across different quality and SLA configurations.

    Useful for helping clients choose the best option for their needs.
    Returns comparison matrix with savings calculations.
    """
    pricing_engine = DynamicPricingEngine(db)

    try:
        comparisons = []

        # Calculate price for each combination
        for accuracy in request.accuracy_requirements:
            for sla_hours in request.sla_hours_options:
                result = await pricing_engine.calculate_task_price(
                    task_type=request.task_type,
                    accuracy_requirement=accuracy,
                    sla_hours=sla_hours
                )

                comparisons.append(
                    PriceComparisonItem(
                        accuracy_requirement=accuracy,
                        sla_hours=sla_hours,
                        price=result['final_price']
                    )
                )

        # Find cheapest and most expensive
        cheapest = min(comparisons, key=lambda x: x.price)
        most_expensive = max(comparisons, key=lambda x: x.price)

        # Calculate savings
        for item in comparisons:
            if item != cheapest:
                item.savings_vs_fastest = round(
                    ((most_expensive.price - item.price) / most_expensive.price) * 100,
                    2
                )

        # Recommend best value (mid-range quality, reasonable SLA)
        # Find item closest to 90% accuracy and 72-168 hour SLA
        recommended = min(
            comparisons,
            key=lambda x: abs(x.accuracy_requirement - 90) + abs(x.sla_hours - 120)
        )

        logger.info(
            f"Price comparison for {request.task_type}: "
            f"${cheapest.price} - ${most_expensive.price}"
        )

        return PriceComparisonResponse(
            task_type=request.task_type,
            comparisons=comparisons,
            cheapest=cheapest,
            most_expensive=most_expensive,
            recommended=recommended
        )

    except Exception as e:
        logger.error(f"Failed to compare prices: {str(e)}", exc_info=True)
        raise ValidationException(f"Price comparison failed: {str(e)}")


# Legacy endpoint for backward compatibility
@router.post("/calculate")
async def calculate_pricing_legacy(
    task_type: str,
    quality_requirement: int = 85,
    sla_hours: int = 168,
    task_count: int = 1,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Legacy pricing endpoint for backward compatibility.

    Use /calculate-task or /calculate-project instead.
    """
    pricing_engine = DynamicPricingEngine(db)

    if task_count > 1:
        result = await pricing_engine.calculate_project_price(
            task_type=task_type,
            task_count=task_count,
            accuracy_requirement=quality_requirement,
            sla_hours=sla_hours
        )
    else:
        result = await pricing_engine.calculate_task_price(
            task_type=task_type,
            accuracy_requirement=quality_requirement,
            sla_hours=sla_hours
        )

    return result
