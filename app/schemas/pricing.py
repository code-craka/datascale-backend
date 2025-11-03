"""
Pydantic schemas for Dynamic Pricing operations.
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from decimal import Decimal


class TaskPriceRequest(BaseModel):
    """Request to calculate task price."""
    task_type: str = Field(
        description="Type of task (e.g., bounding_box, polygon, text_classification)"
    )
    accuracy_requirement: int = Field(
        default=85,
        ge=75,
        le=98,
        description="Required accuracy percentage (75-98)"
    )
    sla_hours: int = Field(
        default=168,
        ge=24,
        description="Delivery time in hours (minimum 24)"
    )
    task_data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Task data for complexity calculation"
    )


class PriceBreakdown(BaseModel):
    """Price calculation breakdown."""
    base_cost: float
    complexity_multiplier: float
    quality_multiplier: float
    sla_multiplier: float
    demand_multiplier: float


class CostAllocation(BaseModel):
    """Cost allocation breakdown."""
    annotator_payment: float = Field(description="Payment to annotator (40%)")
    qa_cost: float = Field(description="Quality assurance cost (12%)")
    platform_cost: float = Field(description="Platform overhead (10%)")
    gross_margin: float = Field(description="Gross margin (40%)")


class TaskPriceParameters(BaseModel):
    """Pricing parameters used."""
    accuracy_requirement: int
    sla_hours: int


class TaskPriceResponse(BaseModel):
    """Response with task pricing."""
    task_type: str
    final_price: float = Field(description="Final price in USD")
    currency: str = "USD"
    breakdown: PriceBreakdown
    cost_allocation: CostAllocation
    parameters: TaskPriceParameters


class ProjectPriceRequest(BaseModel):
    """Request to calculate project price with volume discount."""
    task_type: str
    task_count: int = Field(gt=0, description="Number of tasks in project")
    accuracy_requirement: int = Field(
        default=85,
        ge=75,
        le=98,
        description="Required accuracy percentage"
    )
    sla_hours: int = Field(
        default=168,
        ge=24,
        description="Delivery time in hours"
    )
    sample_task_data: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Sample task data for complexity estimation"
    )


class VolumeDiscount(BaseModel):
    """Volume discount information."""
    percent: float = Field(description="Discount percentage (0-15)")
    amount: float = Field(description="Discount amount in USD")


class ProjectPriceResponse(BaseModel):
    """Response with project pricing including volume discount."""
    task_count: int
    per_task_price: float
    subtotal: float
    volume_discount: VolumeDiscount
    final_total: float
    currency: str = "USD"
    task_pricing: TaskPriceResponse = Field(
        description="Detailed pricing for single task"
    )


class AnnotatorEarningsRequest(BaseModel):
    """Request to estimate annotator earnings."""
    task_price: float = Field(gt=0, description="Task price in USD")
    quality_bonus: float = Field(
        default=0.0,
        ge=0.0,
        le=0.20,
        description="Quality bonus percentage (0-0.20)"
    )


class AnnotatorEarningsResponse(BaseModel):
    """Response with annotator earnings estimate."""
    base_payment: float = Field(description="Base payment (40% of task price)")
    quality_bonus: float = Field(description="Quality bonus amount")
    total_earnings: float = Field(description="Total earnings")
    currency: str = "USD"


class PricingRulesResponse(BaseModel):
    """Response with current pricing rules and constants."""
    base_costs: Dict[str, float] = Field(
        description="Base costs per task type"
    )
    quality_multipliers: Dict[int, float] = Field(
        description="Quality requirement multipliers"
    )
    sla_multipliers: Dict[int, float] = Field(
        description="SLA hour multipliers"
    )
    volume_discounts: Dict[int, float] = Field(
        description="Volume discount tiers"
    )
    cost_allocation: Dict[str, float] = Field(
        description="Cost allocation percentages"
    )
    current_demand_multiplier: float = Field(
        description="Current demand multiplier based on queue"
    )


class TaskEstimateRequest(BaseModel):
    """Request pricing estimate for existing task."""
    task_id: str = Field(description="Task UUID")


class PriceComparisonRequest(BaseModel):
    """Request to compare prices across different configurations."""
    task_type: str
    accuracy_requirements: list[int] = Field(
        description="List of accuracy levels to compare"
    )
    sla_hours_options: list[int] = Field(
        description="List of SLA options to compare"
    )


class PriceComparisonItem(BaseModel):
    """Single price comparison item."""
    accuracy_requirement: int
    sla_hours: int
    price: float
    savings_vs_fastest: Optional[float] = None
    savings_vs_highest_quality: Optional[float] = None


class PriceComparisonResponse(BaseModel):
    """Response with price comparison matrix."""
    task_type: str
    comparisons: list[PriceComparisonItem]
    cheapest: PriceComparisonItem
    most_expensive: PriceComparisonItem
    recommended: PriceComparisonItem = Field(
        description="Recommended option (best value)"
    )
