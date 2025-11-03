from pydantic import BaseModel, EmailStr
from typing import Optional, Dict
from datetime import datetime
from uuid import UUID
from decimal import Decimal

from app.models.tenant import TierEnum, SubscriptionStatusEnum


class TenantBase(BaseModel):
    name: str
    slug: str
    tier: TierEnum


class TenantCreate(TenantBase):
    billing_email: EmailStr
    accuracy_requirement: Optional[int] = 85
    sla_hours: Optional[int] = 168


class TenantUpdate(BaseModel):
    name: Optional[str] = None
    tier: Optional[TierEnum] = None
    billing_email: Optional[EmailStr] = None
    monthly_budget: Optional[Decimal] = None
    accuracy_requirement: Optional[int] = None
    sla_hours: Optional[int] = None


class TenantResponse(TenantBase):
    id: UUID
    subscription_status: SubscriptionStatusEnum
    accuracy_requirement: int
    sla_hours: int
    max_concurrent_projects: int
    created_at: datetime

    class Config:
        from_attributes = True
