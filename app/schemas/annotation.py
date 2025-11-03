from pydantic import BaseModel
from typing import Optional, Dict
from datetime import datetime
from uuid import UUID
from decimal import Decimal


class AnnotationBase(BaseModel):
    annotation_type: str
    annotation_data: Dict


class AnnotationCreate(AnnotationBase):
    task_id: UUID
    time_spent: Optional[int] = None


class AnnotationUpdate(BaseModel):
    annotation_data: Optional[Dict] = None
    review_status: Optional[str] = None
    review_notes: Optional[str] = None


class AnnotationResponse(AnnotationBase):
    id: UUID
    task_id: UUID
    user_id: UUID
    confidence_score: Optional[Decimal]
    time_spent: Optional[int]
    reviewed_by: Optional[UUID]
    review_status: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
