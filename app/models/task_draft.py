from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid

from app.db.base import Base


class TaskDraft(Base):
    """
    Stores partial/draft work from incomplete or abandoned tasks.
    Allows new annotators to resume work instead of starting from scratch.
    """
    __tablename__ = "task_drafts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=False)

    # Draft annotation data (JSONB for flexibility)
    draft_data = Column(JSONB, nullable=False)
    # Example structure:
    # {
    #   "type": "bounding_box",
    #   "partial_annotations": [...],
    #   "completion_percentage": 45,
    #   "last_updated": "2025-01-15T10:30:00Z"
    # }

    # Metadata
    completion_percentage = Column(Integer, default=0)  # 0-100
    time_spent = Column(Integer, default=0)  # seconds spent before abandonment
    version = Column(Integer, default=1)  # Version number for multiple drafts
    notes = Column(Text)  # Optional notes from annotator

    # Tracking
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
