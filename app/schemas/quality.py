"""
Pydantic schemas for Quality Assurance operations.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from decimal import Decimal


class QAScores(BaseModel):
    """Quality assurance score breakdown."""
    completeness: float = Field(description="Completeness score (0-100)")
    format: float = Field(description="Format validation score (0-100)")
    consistency: float = Field(description="Consistency check score (0-100)")
    overall: float = Field(description="Overall weighted score (0-100)")


class AutomatedQAResponse(BaseModel):
    """Response from automated QA check."""
    annotation_id: str
    audit_type: str = "automated"
    scores: QAScores
    passed: bool
    issues: List[str] = Field(default_factory=list)
    feedback: str
    next_stage: str = Field(description="Next QA stage: peer_review or rejected")


class PeerReviewRequest(BaseModel):
    """Request to assign peer review."""
    annotation_id: UUID
    exclude_user_id: Optional[UUID] = Field(
        default=None,
        description="User ID to exclude (original annotator)"
    )


class PeerReviewResponse(BaseModel):
    """Response after peer review assignment."""
    annotation_id: str
    peer_reviewer_id: Optional[str]
    peer_reviewer_email: Optional[str]
    status: str = Field(description="assigned or no_reviewer_available")
    message: str


class ExpertReviewCheckResponse(BaseModel):
    """Response for expert review requirement check."""
    annotation_id: str
    expert_review_required: bool
    reason: Optional[str] = None
    peer_review_count: int


class ConsensusVotingRequest(BaseModel):
    """Request for consensus voting."""
    annotation_id: UUID
    num_experts: int = Field(default=3, ge=2, le=5, description="Number of expert opinions")


class ConsensusVotingResponse(BaseModel):
    """Response from consensus voting."""
    annotation_id: str = Field(default="")
    status: str = Field(description="complete or pending")
    consensus_passed: Optional[bool] = None
    votes: Optional[Dict[str, int]] = Field(
        default=None,
        description="Vote counts: {passed: N, failed: M}"
    )
    average_score: Optional[float] = None
    expert_reviews: int = Field(description="Number of expert reviews received")
    message: Optional[str] = None
    next_stage: Optional[str] = None


class AuditHistoryItem(BaseModel):
    """Single audit history entry."""
    audit_type: str = Field(description="automated, peer_review, expert_review, or consensus")
    overall_score: float
    passed: bool
    created_at: Optional[str] = None


class QAStatusResponse(BaseModel):
    """Current QA status for an annotation."""
    annotation_id: str
    current_stage: Optional[str] = Field(description="Current review stage")
    review_status: Optional[str]
    audit_history: List[AuditHistoryItem] = Field(default_factory=list)
    total_audits: int


class QualityAuditCreate(BaseModel):
    """Create manual quality audit (for peer/expert reviews)."""
    annotation_id: UUID
    audit_type: str = Field(description="peer_review or expert_review")
    overall_score: float = Field(ge=0, le=100, description="Overall quality score (0-100)")
    passed: bool
    feedback: Optional[str] = None
    issues: Optional[List[str]] = Field(default_factory=list)


class QualityAuditResponse(BaseModel):
    """Response after creating quality audit."""
    id: str
    annotation_id: str
    task_id: str
    audit_type: str
    auditor_id: Optional[str]
    overall_score: Decimal
    passed: bool
    feedback: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class QualityMetrics(BaseModel):
    """Quality metrics for reporting."""
    total_annotations: int
    automated_qa_passed: int
    automated_qa_failed: int
    peer_reviews_completed: int
    expert_reviews_completed: int
    consensus_votes_completed: int
    average_quality_score: float
    pass_rate: float = Field(description="Percentage of annotations that passed (0-100)")
