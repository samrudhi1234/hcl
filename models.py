"""
models.py — Pydantic schemas for structured agent output.
"""
from pydantic import BaseModel, Field
from typing import Literal, Optional
from datetime import datetime


class ExpenseDecision(BaseModel):
    expense_id: str
    category: str
    claimed_amount: float
    approved_amount: float
    rejected_amount: float
    rejection_reason: Optional[str] = None
    policy_reference: Optional[str] = None


class AuditTrail(BaseModel):
    tools_called: list[str]
    policy_sections_retrieved: list[str]
    limit_checks_performed: list[str]
    issues_found: list[str]


class ReimbursementDecision(BaseModel):
    claim_id: str
    decision: Literal["Approved", "Partially Approved", "Rejected", "Manual Review"]
    approved_amount: float
    rejected_amount: float
    confidence: float = Field(ge=0.0, le=1.0, description="Agent confidence 0–1")
    expense_breakdown: list[ExpenseDecision]
    missing_documents: list[str]
    policy_references: list[str]
    explanation: str = Field(description="Plain-English summary of the decision")
    manual_review_reason: Optional[str] = Field(
        None, description="Populated when decision is Manual Review"
    )
    required_approver: Optional[str] = Field(
        None, description="Who must approve based on total amount"
    )
    audit_trail: AuditTrail
    processed_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat() + "Z"
    )
