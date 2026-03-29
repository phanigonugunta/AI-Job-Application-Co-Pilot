"""
graph/state.py
LangGraph state schema for the Job Co-pilot workflow.
Uses TypedDict for strict type checking and graph serialization.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict


class AppState(TypedDict, total=False):
    # ── Identity ──────────────────────────────────────────────
    user_id:            str
    application_id:     str
    langgraph_thread_id: str

    # ── Inputs ────────────────────────────────────────────────
    resume_text:        str
    jd_text:            str
    company_name:       str
    job_title:          str

    # ── Embeddings ────────────────────────────────────────────
    resume_embedding:   List[float]
    jd_embedding:       List[float]

    # ── Agent outputs ─────────────────────────────────────────
    gap_report:         Dict[str, Any]       # from GapAnalysisAgent
    draft_tailored_resume: str               # pre-HITL draft
    tailored_resume:    str                  # human-approved final
    interview_questions: List[Dict[str, Any]]
    cold_email:         str
    roadmap:            Dict[str, Any]

    # ── Scoring ───────────────────────────────────────────────
    scoring_result:     Dict[str, Any]       # ScoringResult.to_dict()

    # ── Human-in-the-loop ─────────────────────────────────────
    human_approved:     bool
    human_edits:        str                  # user-edited resume text (optional)

    # ── Lifecycle ─────────────────────────────────────────────
    status:             str
    error_message:      Optional[str]
    retry_count:        int
