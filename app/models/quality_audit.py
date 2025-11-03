from sqlalchemy import Column, String, DECIMAL, DateTime, ForeignKey, Boolean, Text, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid
import enum

from app.db.base import Base


class AuditType(str, enum.Enum):
    automated = "automated"
    peer_review = "peer_review"
    expert_review = "expert_review"
    consensus = "consensus"


class QualityAudit(Base):
    __tablename__ = "quality_audits"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False)
    annotation_id = Column(UUID(as_uuid=True), ForeignKey('annotations.id'))

    audit_type = Column(SQLEnum(AuditType), nullable=False)
    auditor_id = Column(UUID(as_uuid=True), ForeignKey('users.id'))

    # Scores
    accuracy_score = Column(DECIMAL(5, 2))
    completeness_score = Column(DECIMAL(5, 2))
    consistency_score = Column(DECIMAL(5, 2))
    overall_score = Column(DECIMAL(5, 2))

    # Result
    passed = Column(Boolean)
    issues = Column(JSONB, default=[])
    feedback = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
