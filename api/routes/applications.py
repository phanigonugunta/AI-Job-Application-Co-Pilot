"""
api/routes/applications.py
Application submission, status polling, HITL approval, and results retrieval.
"""
from __future__ import annotations

import uuid
from typing import Optional

import structlog
from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import text

from api.models import (
    ApproveResumeRequest,
    ApplicationResultsResponse,
    ApplicationStatusResponse,
    ScoringResponse,
    SubmitApplicationRequest,
    SubmitApplicationResponse,
    UpdateOutcomeRequest,
)
from db.connection import get_session
from graph.workflow import get_workflow_state, resume_workflow, run_workflow

router = APIRouter(prefix="/applications", tags=["Applications"])
log = structlog.get_logger()


# ── POST /applications/submit ─────────────────────────────────────────────────

@router.post("/submit", response_model=SubmitApplicationResponse, status_code=202)
async def submit_application(
    body: SubmitApplicationRequest,
    background_tasks: BackgroundTasks,
):
    """
    Kick off the LangGraph workflow asynchronously.
    Returns immediately with application_id for polling.
    The graph will pause at the HITL interrupt node.
    """
    app_id    = str(uuid.uuid4())
    thread_id = f"thread_{app_id}"
    user_id   = body.user_id or str(uuid.uuid4())

    initial_state = {
        "user_id":      user_id,
        "application_id": app_id,
        "langgraph_thread_id": thread_id,
        "resume_text":  body.resume_text,
        "jd_text":      body.jd_text,
        "company_name": body.company_name or "",
        "job_title":    body.job_title or "",
        "retry_count":  0,
        "human_approved": False,
        "status": "submitted",
    }

    # Run workflow in background so POST returns immediately
    background_tasks.add_task(_run_workflow_bg, initial_state, thread_id)

    log.info("api.submit", app_id=app_id, thread_id=thread_id)
    return SubmitApplicationResponse(
        application_id=app_id,
        thread_id=thread_id,
        status="submitted",
        message="Workflow started. Poll /applications/{id}/status for updates.",
    )


async def _run_workflow_bg(initial_state: dict, thread_id: str):
    """Background task runner for LangGraph workflow."""
    try:
        await run_workflow(initial_state, thread_id)
    except Exception as exc:  # noqa: BLE001
        log.error("api.workflow_bg_error", thread_id=thread_id, error=str(exc))


# ── GET /applications/{id}/status ─────────────────────────────────────────────

@router.get("/{application_id}/status", response_model=ApplicationStatusResponse)
async def get_status(application_id: str):
    """Poll workflow status — returns current node and composite score."""
    async with get_session() as session:
        row = await session.execute(
            text("SELECT status, composite_score, created_at FROM job_applications WHERE id = :id"),
            {"id": application_id},
        )
        result = row.fetchone()

    if not result:
        raise HTTPException(status_code=404, detail="Application not found")

    return ApplicationStatusResponse(
        application_id=application_id,
        status=result.status,
        composite_score=result.composite_score,
        created_at=result.created_at,
    )


# ── POST /applications/{id}/approve ───────────────────────────────────────────

@router.post("/{application_id}/approve", response_model=ApplicationStatusResponse)
async def approve_resume(
    application_id: str,
    body: ApproveResumeRequest,
    background_tasks: BackgroundTasks,
):
    """
    Resume the HITL interrupt with the human's decision.
    If approved=True, the graph continues to cold_email → roadmap → store.
    If approved=False, it loops back to resume_tailor.
    """
    # Get thread_id from DB
    async with get_session() as session:
        row = await session.execute(
            text("SELECT langgraph_thread_id, status FROM job_applications WHERE id = :id"),
            {"id": application_id},
        )
        result = row.fetchone()

    if not result:
        raise HTTPException(status_code=404, detail="Application not found")
    if result.status not in ("awaiting_review", "analyzing"):
        raise HTTPException(
            status_code=409,
            detail=f"Application is in status '{result.status}', not awaiting review.",
        )

    thread_id = result.langgraph_thread_id or f"thread_{application_id}"

    background_tasks.add_task(
        _resume_workflow_bg,
        thread_id,
        body.approved,
        body.edited_resume,
    )

    return ApplicationStatusResponse(
        application_id=application_id,
        status="approved" if body.approved else "re_tailoring",
    )


async def _resume_workflow_bg(thread_id: str, approved: bool, edits: Optional[str]):
    try:
        await resume_workflow(thread_id=thread_id, human_approved=approved, human_edits=edits)
    except Exception as exc:  # noqa: BLE001
        log.error("api.resume_workflow_error", thread_id=thread_id, error=str(exc))


# ── GET /applications/{id}/results ────────────────────────────────────────────

@router.get("/{application_id}/results", response_model=ApplicationResultsResponse)
async def get_results(application_id: str):
    """Return all agent outputs for a completed application."""
    async with get_session() as session:
        row = await session.execute(
            text(
                "SELECT status, match_score, quality_score, readiness_score, "
                "strength_score, composite_score, gap_report, "
                "draft_tailored_resume, tailored_resume, interview_questions, "
                "cold_email, roadmap, created_at "
                "FROM job_applications WHERE id = :id"
            ),
            {"id": application_id},
        )
        r = row.fetchone()

    if not r:
        raise HTTPException(status_code=404, detail="Application not found")

    scoring = None
    if r.composite_score is not None:
        from api.models import ScoreBreakdown
        import os
        W_MATCH      = float(os.getenv("WEIGHT_MATCH",     "0.40"))
        W_QUALITY    = float(os.getenv("WEIGHT_QUALITY",   "0.25"))
        W_READINESS  = float(os.getenv("WEIGHT_READINESS", "0.20"))
        W_STRENGTH   = float(os.getenv("WEIGHT_STRENGTH",  "0.15"))
        scoring = ScoringResponse(
            match_score=r.match_score or 0,
            quality_score=r.quality_score or 0,
            readiness_score=r.readiness_score or 0,
            strength_score=r.strength_score or 0,
            composite_score=r.composite_score or 0,
            breakdown={
                "match":     ScoreBreakdown(score=r.match_score or 0,     weight=W_MATCH,     weighted=round((r.match_score or 0) * W_MATCH, 4)),
                "quality":   ScoreBreakdown(score=r.quality_score or 0,   weight=W_QUALITY,   weighted=round((r.quality_score or 0) * W_QUALITY, 4)),
                "readiness": ScoreBreakdown(score=r.readiness_score or 0, weight=W_READINESS, weighted=round((r.readiness_score or 0) * W_READINESS, 4)),
                "strength":  ScoreBreakdown(score=r.strength_score or 0,  weight=W_STRENGTH,  weighted=round((r.strength_score or 0) * W_STRENGTH, 4)),
            },
        )

    return ApplicationResultsResponse(
        application_id=application_id,
        status=r.status,
        scoring=scoring,
        gap_report=r.gap_report,
        draft_tailored_resume=r.draft_tailored_resume,
        tailored_resume=r.tailored_resume,
        interview_questions=r.interview_questions,
        cold_email=r.cold_email,
        roadmap=r.roadmap,
        created_at=r.created_at,
    )


# ── PATCH /applications/{id}/outcome ──────────────────────────────────────────

@router.patch("/{application_id}/outcome", status_code=204)
async def update_outcome(application_id: str, body: UpdateOutcomeRequest):
    """
    Record the real-world outcome (interview / offer / rejected).
    Updates both the job_applications.status and user counters.
    Also nudges the user's skill_weight_vector toward the JD embedding.
    """
    async with get_session() as session:
        row = await session.execute(
            text("SELECT user_id, jd_embedding FROM job_applications WHERE id = :id"),
            {"id": application_id},
        )
        r = row.fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Application not found")

        await session.execute(
            text("UPDATE job_applications SET status = :status WHERE id = :id"),
            {"status": body.status, "id": application_id},
        )

        # Update user outcome counters
        counter_col = {
            "interview": "interviews_count",
            "offer":     "offers_count",
            "rejected":  "rejections_count",
        }[body.status]
        await session.execute(
            text(f"UPDATE users SET {counter_col} = {counter_col} + 1 WHERE id = :id"),
            {"id": str(r.user_id)},
        )

        # If offer/interview → positively reinforce by averaging JD embedding into skill_weight_vector
        if body.status in ("interview", "offer") and r.jd_embedding is not None:
            await session.execute(
                text(
                    "UPDATE users SET skill_weight_vector = "
                    "CASE WHEN skill_weight_vector IS NULL THEN :emb::vector "
                    "     ELSE ((skill_weight_vector + :emb::vector) / 2.0) "
                    "END WHERE id = :id"
                ),
                {"emb": r.jd_embedding, "id": str(r.user_id)},
            )
