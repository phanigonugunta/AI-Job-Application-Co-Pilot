"""
api/models.py
Pydantic v2 request/response models for the FastAPI backend.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# ── Requests ──────────────────────────────────────────────────────────────────

class SubmitApplicationRequest(BaseModel):
    user_id:      Optional[str] = None     # auto-generated if absent
    resume_text:  str = Field(..., min_length=100)
    jd_text:      str = Field(..., min_length=50)
    company_name: Optional[str] = None
    job_title:    Optional[str] = None


class ApproveResumeRequest(BaseModel):
    approved:     bool
    edited_resume: Optional[str] = None    # if user edits the draft


class UpdateOutcomeRequest(BaseModel):
    """Update application outcome after the fact (interview/offer/rejection)."""
    status: str = Field(..., pattern="^(interview|offer|rejected)$")


# ── Responses ─────────────────────────────────────────────────────────────────

class ScoreBreakdown(BaseModel):
    score:    float
    weight:   float
    weighted: float


class ScoringResponse(BaseModel):
    match_score:     float
    quality_score:   float
    readiness_score: float
    strength_score:  float
    composite_score: float
    breakdown:       Dict[str, ScoreBreakdown]


class ApplicationStatusResponse(BaseModel):
    application_id:  str
    status:          str
    composite_score: Optional[float] = None
    current_node:    Optional[str]   = None
    created_at:      Optional[datetime] = None


class ApplicationResultsResponse(BaseModel):
    application_id:      str
    status:              str
    scoring:             Optional[ScoringResponse] = None
    gap_report:          Optional[Dict[str, Any]]  = None
    draft_tailored_resume: Optional[str]           = None
    tailored_resume:     Optional[str]             = None
    interview_questions: Optional[List[Dict]]      = None
    cold_email:          Optional[str]             = None
    roadmap:             Optional[Dict[str, Any]]  = None
    created_at:          Optional[datetime]        = None


class SubmitApplicationResponse(BaseModel):
    application_id:  str
    thread_id:       str
    status:          str
    message:         str


# ── Analytics ─────────────────────────────────────────────────────────────────

class AnalyticsOutcomeResponse(BaseModel):
    user_id:         str
    total:           int
    interviews:      int
    offers:          int
    rejections:      int
    pending:         int
    avg_composite:   Optional[float] = None
    score_history:   List[Dict] = Field(default_factory=list)
