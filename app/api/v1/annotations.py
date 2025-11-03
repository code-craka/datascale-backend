from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from uuid import UUID

from app.db.session import get_db
from app.models.annotation import Annotation
from app.models.user import User
from app.schemas.annotation import AnnotationCreate, AnnotationResponse, AnnotationUpdate
from app.core.exceptions import ResourceNotFoundException
from app.api.deps import get_current_user

router = APIRouter()


@router.post("/", response_model=AnnotationResponse, status_code=201)
async def create_annotation(
    annotation: AnnotationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new annotation"""
    new_annotation = Annotation(
        task_id=annotation.task_id,
        user_id=current_user.id,
        annotation_type=annotation.annotation_type,
        annotation_data=annotation.annotation_data,
        time_spent=annotation.time_spent
    )

    db.add(new_annotation)
    await db.commit()
    await db.refresh(new_annotation)

    return new_annotation


@router.get("/task/{task_id}", response_model=List[AnnotationResponse])
async def list_annotations_for_task(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """List all annotations for a task"""
    result = await db.execute(
        select(Annotation).where(Annotation.task_id == task_id)
    )
    annotations = result.scalars().all()

    return annotations


@router.get("/{annotation_id}", response_model=AnnotationResponse)
async def get_annotation(
    annotation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get annotation details"""
    result = await db.execute(
        select(Annotation).where(Annotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()

    if not annotation:
        raise ResourceNotFoundException("Annotation")

    return annotation


@router.put("/{annotation_id}", response_model=AnnotationResponse)
async def update_annotation(
    annotation_id: UUID,
    annotation_update: AnnotationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update annotation"""
    result = await db.execute(
        select(Annotation).where(Annotation.id == annotation_id)
    )
    annotation = result.scalar_one_or_none()

    if not annotation:
        raise ResourceNotFoundException("Annotation")

    # Update fields
    update_data = annotation_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(annotation, field, value)

    await db.commit()
    await db.refresh(annotation)

    return annotation
