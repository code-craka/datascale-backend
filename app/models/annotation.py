from sqlalchemy import Column, String, Integer, DECIMAL, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
import uuid

from app.db.base import Base


class Annotation(Base):
    __tablename__ = "annotations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id = Column(UUID(as_uuid=True), ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id'), nullable=False)

    # Full annotation data stored in JSONB (replaces MongoDB)
    annotation_data = Column(JSONB, nullable=False)
    # Example structure:
    # {
    #   "type": "bounding_box",
    #   "annotations": [
    #     {
    #       "id": "uuid",
    #       "label": "car",
    #       "bbox": {"x": 100, "y": 150, "width": 200, "height": 150},
    #       "confidence": 0.95,
    #       "attributes": {"color": "red"}
    #     }
    #   ],
    #   "image": {"url": "s3://...", "width": 1920, "height": 1080},
    #   "version": 1
    # }

    # Quick Access Metadata
    annotation_type = Column(String(100))
    confidence_score = Column(DECIMAL(5, 2))
    time_spent = Column(Integer)  # seconds

    # Review
    reviewed_by = Column(UUID(as_uuid=True), ForeignKey('users.id'))
    review_status = Column(String(50))
    review_notes = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
