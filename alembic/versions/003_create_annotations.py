"""Create annotations table with JSONB storage

Revision ID: 003_create_annotations
Revises: 002_create_projects_and_tasks
Create Date: 2025-11-03 10:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

# revision identifiers, used by Alembic.
revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Create annotations table using PostgreSQL JSONB for flexible schema.

    JSONB annotation_data example structure:
    {
      "type": "bounding_box",
      "annotations": [
        {
          "id": "uuid",
          "label": "car",
          "bbox": {"x": 100, "y": 150, "width": 200, "height": 150},
          "confidence": 0.95,
          "attributes": {"color": "red", "occluded": false}
        }
      ],
      "image": {
        "url": "s3://bucket/image.jpg",
        "width": 1920,
        "height": 1080
      },
      "version": 1,
      "time_spent_seconds": 145
    }
    """
    # Create annotations table
    op.create_table(
        'annotations',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('task_id', UUID(as_uuid=True), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('annotation_data', JSONB, nullable=False, comment='Full annotation with bboxes, polygons, segmentation, etc.'),
        sa.Column('annotation_type', sa.String(100), nullable=False, comment='bounding_box, polygon, segmentation, classification, etc.'),
        sa.Column('confidence_score', sa.DECIMAL(5, 2), comment='Annotator confidence (0-100)'),
        sa.Column('time_spent', sa.Integer, comment='Time spent in seconds'),
        sa.Column('reviewed_by', UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('review_status', sa.String(50), server_default='pending'),
        sa.Column('review_notes', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        comment='Flexible JSONB storage for all annotation types (bboxes, polygons, segmentation, etc.)'
    )

    # Add JSONB GIN index for fast queries on annotation_data
    op.create_index(
        'idx_annotations_data_gin',
        'annotations',
        ['annotation_data'],
        postgresql_using='gin',
        postgresql_ops={'annotation_data': 'jsonb_path_ops'}
    )

    # Add regular indexes for performance
    op.create_index('idx_annotations_task_id', 'annotations', ['task_id'])
    op.create_index('idx_annotations_user_id', 'annotations', ['user_id'])
    op.create_index('idx_annotations_created_at_desc', 'annotations', [sa.text('created_at DESC')])
    op.create_index('idx_annotations_type', 'annotations', ['annotation_type'])
    op.create_index('idx_annotations_review_status', 'annotations', ['review_status'])


def downgrade() -> None:
    # Drop indexes first
    op.drop_index('idx_annotations_review_status', table_name='annotations')
    op.drop_index('idx_annotations_type', table_name='annotations')
    op.drop_index('idx_annotations_created_at_desc', table_name='annotations')
    op.drop_index('idx_annotations_user_id', table_name='annotations')
    op.drop_index('idx_annotations_task_id', table_name='annotations')
    op.drop_index('idx_annotations_data_gin', table_name='annotations')

    # Drop table
    op.drop_table('annotations')
