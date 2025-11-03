from sqlalchemy import Column, String, Integer, DECIMAL, DateTime, ForeignKey, Enum as SQLEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
import uuid
import enum

from app.db.base import Base


class UserRole(str, enum.Enum):
    client_admin = "client_admin"
    client_user = "client_user"
    annotator = "annotator"
    reviewer = "reviewer"
    admin = "admin"


class UserStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"
    suspended = "suspended"


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey('tenants.id', ondelete='CASCADE'), nullable=True)

    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)

    role = Column(SQLEnum(UserRole), nullable=False)
    status = Column(SQLEnum(UserStatus), default=UserStatus.active)

    # Profile
    first_name = Column(String(100))
    last_name = Column(String(100))
    avatar_url = Column(String(500))

    # Annotator Specific
    skills = Column(JSONB, default=[])
    clearance_level = Column(String(50))
    hourly_rate = Column(DECIMAL(8, 2))

    # Performance Metrics
    rating = Column(DECIMAL(3, 2), default=0)
    tasks_completed = Column(Integer, default=0)
    accuracy_score = Column(DECIMAL(5, 2), default=0)

    # Auth
    email_verified_at = Column(DateTime(timezone=True))
    last_login_at = Column(DateTime(timezone=True))

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Add index for tenant + role queries
    __table_args__ = (
        {'schema': None}
    )
