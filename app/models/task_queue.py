from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Computed
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid

from app.db.base import Base


class TaskQueue(Base):
    __tablename__ = "task_queue"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False)

    # Priority Calculation
    base_priority = Column(Integer)
    tenant_tier_weight = Column(Integer)  # 10 for enterprise, 5 for startup, 1 for academic
    sla_urgency_score = Column(Integer)  # Based on deadline proximity
    calculated_priority = Column(
        Integer,
        Computed("base_priority + tenant_tier_weight + sla_urgency_score")
    )

    # Queue Position
    queue_position = Column(Integer)
    estimated_start_time = Column(DateTime(timezone=True))

    # Status
    queue_status = Column(String(50), default='queued')

    created_at = Column(DateTime(timezone=True), server_default=func.now())
