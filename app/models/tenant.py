from sqlalchemy import Column, String, Integer, DECIMAL, DateTime, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid
import enum

from app.db.base import Base


class TierEnum(str, enum.Enum):
    academic = "academic"
    startup = "startup"
    enterprise = "enterprise"


class SubscriptionStatusEnum(str, enum.Enum):
    trial = "trial"
    active = "active"
    past_due = "past_due"
    cancelled = "cancelled"


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    tier = Column(SQLEnum(TierEnum), nullable=False)

    # Subscription
    subscription_status = Column(
        SQLEnum(SubscriptionStatusEnum),
        default=SubscriptionStatusEnum.trial
    )
    subscription_started_at = Column(DateTime(timezone=True))
    subscription_ends_at = Column(DateTime(timezone=True))
    monthly_budget = Column(DECIMAL(10, 2))

    # SLA Configuration
    accuracy_requirement = Column(Integer, default=85)
    sla_hours = Column(Integer, default=168)
    max_concurrent_projects = Column(Integer, default=3)

    # Billing
    billing_email = Column(String(255))
    stripe_customer_id = Column(String(255))

    # Metadata
    settings = Column(JSONB, default={})

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )
    deleted_at = Column(DateTime(timezone=True))
