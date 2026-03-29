"""
graph/nodes.py
LangGraph node functions for the Job Co-pilot workflow.

Graph flow:
  ingest → analyze → gap_analysis → [resume_tailor ‖ interview_prep] →
  human_review ← (conditional loop) → cold_email → roadmap → store_results
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import structlog

from a2a.client import a2a_client
from graph.state import AppState
from scoring.calculator import calculate_scores
from scoring.embeddings import get_embedding

log = structlog.get_logger()


# ── 1. INGEST ─────────────────────────────────────────────────────────────────

async def ingest_node(state: AppState) -> AppState:
    """
    Parse resume input (already extracted text), generate embedding,
    persist resume row to Postgres, and initialise the application record.
    """
    log.info("node.ingest", user_id=state.get("user_id"))

    resume_text = state["resume_text"]
    user_id     = state.get("user_id", str(uuid.uuid4()))
    app_id      = state.get("application_id", str(uuid.uuid4()))

    # Generate resume embedding
    resume_embedding = await get_embedding(resume_text)

    # Persist to DB (best-effort — don't fail the workflow on DB errors)
    try:
        from db.connection import get_session
        from sqlalchemy import text

        async with get_session() as session:
            # Upsert user
            await session.execute(
                text(
                    "INSERT INTO users (id, email) VALUES (:id, :email) "
                    "ON CONFLICT (email) DO NOTHING"
                ),
                {"id": user_id, "email": f"user_{user_id[:8]}@copilot.local"},
            )
            # Insert resume
            emb_str = "[" + ",".join(map(str, resume_embedding)) + "]"
            await session.execute(
                text(
                    "INSERT INTO resumes (id, user_id, raw_text, embedding) "
                    "VALUES (:id, :user_id, :raw_text, :emb::vector)"
                ),
                {"id": app_id, "user_id": user_id, "raw_text": resume_text, "emb": emb_str},
            )
            # Create job_application shell
            await session.execute(
                text(
                    "INSERT INTO job_applications (id, user_id, resume_id, jd_text, status) "
                    "VALUES (:id, :user_id, :resume_id, :jd_text, 'analyzing')"
                ),
                {
                    "id": app_id,
                    "user_id": user_id,
                    "resume_id": app_id,
                    "jd_text": state["jd_text"],
                },
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("node.ingest.db_error", error=str(exc))

    return {
        **state,
        "user_id": user_id,
        "application_id": app_id,
        "resume_embedding": resume_embedding,
        "status": "analyzing",
    }


# ── 2. ANALYZE ────────────────────────────────────────────────────────────────

async def analyze_node(state: AppState) -> AppState:
    """Embed the JD and compute 4-dimension scores."""
    log.info("node.analyze", application_id=state.get("application_id"))

    jd_embedding = await get_embedding(state["jd_text"])

    # We calculate preliminary scores here; readiness will be updated after gap analysis
    scoring_result = await calculate_scores(
        resume_text=state["resume_text"],
        jd_text=state["jd_text"],
        resume_embedding=state["resume_embedding"],
        jd_embedding=jd_embedding,
        gap_report=None,  # Not yet available; readiness defaults to 50%
    )

    return {
        **state,
        "jd_embedding": jd_embedding,
        "scoring_result": scoring_result.to_dict(),
    }


# ── 3. GAP ANALYSIS ──────────────────────────────────────────────────────────

async def gap_analysis_node(state: AppState) -> AppState:
    """Call GapAnalysisAgent via A2A and update readiness score."""
    log.info("node.gap_analysis", application_id=state.get("application_id"))

    gap_report = await a2a_client.run_skill(
        skill="gap_analysis",
        payload={"resume_text": state["resume_text"], "jd_text": state["jd_text"]},
    )

    # Recalculate scores with actual readiness
    updated_scoring = await calculate_scores(
        resume_text=state["resume_text"],
        jd_text=state["jd_text"],
        resume_embedding=state["resume_embedding"],
        jd_embedding=state["jd_embedding"],
        gap_report=gap_report,
    )

    # Persist scores and gap report
    try:
        from db.connection import get_session
        from sqlalchemy import text
        jd_emb_str = "[" + ",".join(map(str, state["jd_embedding"])) + "]"
        async with get_session() as session:
            await session.execute(
                text(
                    "UPDATE job_applications SET "
                    "jd_embedding = :jd_emb::vector, "
                    "match_score = :match, quality_score = :quality, "
                    "readiness_score = :readiness, strength_score = :strength, "
                    "composite_score = :composite, gap_report = :gap::jsonb, "
                    "company_name = :company, job_title = :title "
                    "WHERE id = :id"
                ),
                {
                    "jd_emb": jd_emb_str,
                    "match":     updated_scoring.match_score,
                    "quality":   updated_scoring.quality_score,
                    "readiness": updated_scoring.readiness_score,
                    "strength":  updated_scoring.strength_score,
                    "composite": updated_scoring.composite_score,
                    "gap":       json.dumps(gap_report),
                    "company":   state.get("company_name", ""),
                    "title":     state.get("job_title", ""),
                    "id":        state["application_id"],
                },
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("node.gap_analysis.db_error", error=str(exc))

    return {
        **state,
        "gap_report": gap_report,
        "scoring_result": updated_scoring.to_dict(),
        "status": "gap_analyzed",
    }


# ── 4a. RESUME TAILOR ────────────────────────────────────────────────────────

async def resume_tailor_node(state: AppState) -> AppState:
    """Call ResumeTailorAgent via A2A."""
    log.info("node.resume_tailor", application_id=state.get("application_id"),
             retry=state.get("retry_count", 0))

    # If human edits were provided during HITL, incorporate them as seed
    base_resume = state.get("human_edits") or state["resume_text"]

    result = await a2a_client.run_skill(
        skill="resume_tailor",
        payload={
            "resume_text": base_resume,
            "jd_text": state["jd_text"],
            "gap_report": state.get("gap_report", {}),
        },
    )
    draft = result.get("tailored_resume", "")

    try:
        from db.connection import get_session
        from sqlalchemy import text
        async with get_session() as session:
            await session.execute(
                text("UPDATE job_applications SET draft_tailored_resume = :draft, status = 'awaiting_review' WHERE id = :id"),
                {"draft": draft, "id": state["application_id"]},
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("node.resume_tailor.db_error", error=str(exc))

    return {
        **state,
        "draft_tailored_resume": draft,
        "status": "awaiting_review",
        "human_approved": False,
    }


# ── 4b. INTERVIEW PREP ───────────────────────────────────────────────────────

async def interview_prep_node(state: AppState) -> AppState:
    """Call InterviewPrepAgent via A2A."""
    log.info("node.interview_prep", application_id=state.get("application_id"))

    result = await a2a_client.run_skill(
        skill="interview_prep",
        payload={
            "jd_text": state["jd_text"],
            "gap_report": state.get("gap_report", {}),
        },
    )
    return {**state, "interview_questions": result.get("questions", [])}


# ── 5. PARALLEL FORK (runs 4a + 4b simultaneously) ────────────────────────────

async def parallel_fork_node(state: AppState) -> AppState:
    """Fan out resume tailor and interview prep concurrently."""
    log.info("node.parallel_fork", application_id=state.get("application_id"))

    tailor_task  = resume_tailor_node(state)
    prep_task    = interview_prep_node(state)
    tailor_state, prep_state = await asyncio.gather(tailor_task, prep_task)

    return {
        **state,
        "draft_tailored_resume": tailor_state.get("draft_tailored_resume", ""),
        "interview_questions":   prep_state.get("interview_questions", []),
        "status": "awaiting_review",
        "human_approved": False,
    }


# ── 6. HUMAN REVIEW (INTERRUPT NODE) ─────────────────────────────────────────

async def human_review_node(state: AppState) -> AppState:
    """
    This node is declared as an interrupt point.
    LangGraph will pause graph execution here and wait for the workflow
    to be resumed via resume_workflow() with updated state (human edits).
    This function itself is a no-op — the logic is in the graph interrupt.
    """
    log.info("node.human_review.paused", application_id=state.get("application_id"))

    # If human has already approved (resumed state), pass through
    if state.get("human_approved"):
        final_resume = state.get("human_edits") or state.get("draft_tailored_resume", "")
        return {**state, "tailored_resume": final_resume}

    return {**state, "status": "awaiting_review"}


# ── 7. COLD EMAIL ────────────────────────────────────────────────────────────

async def cold_email_node(state: AppState) -> AppState:
    """Call ColdEmailAgent via A2A."""
    log.info("node.cold_email", application_id=state.get("application_id"))

    result = await a2a_client.run_skill(
        skill="cold_email",
        payload={
            "resume_text": state.get("tailored_resume") or state["resume_text"],
            "jd_text": state["jd_text"],
            "company_name": state.get("company_name", ""),
        },
    )
    return {**state, "cold_email": result.get("email", "")}


# ── 8. ROADMAP ────────────────────────────────────────────────────────────────

async def roadmap_node(state: AppState) -> AppState:
    """Call RoadmapAgent via A2A."""
    log.info("node.roadmap", application_id=state.get("application_id"))

    result = await a2a_client.run_skill(
        skill="roadmap",
        payload={
            "gap_report": state.get("gap_report", {}),
            "jd_text": state["jd_text"],
        },
    )
    return {**state, "roadmap": result}


# ── 9. STORE RESULTS ─────────────────────────────────────────────────────────

async def store_results_node(state: AppState) -> AppState:
    """Persist all agent outputs to Postgres and update skill_weight_vector."""
    log.info("node.store_results", application_id=state.get("application_id"))

    try:
        from db.connection import get_session
        from sqlalchemy import text

        async with get_session() as session:
            await session.execute(
                text(
                    "UPDATE job_applications SET "
                    "tailored_resume = :tailored, "
                    "interview_questions = :questions::jsonb, "
                    "cold_email = :email, "
                    "roadmap = :roadmap::jsonb, "
                    "status = 'complete' "
                    "WHERE id = :id"
                ),
                {
                    "tailored":  state.get("tailored_resume", ""),
                    "questions": json.dumps(state.get("interview_questions", [])),
                    "email":     state.get("cold_email", ""),
                    "roadmap":   json.dumps(state.get("roadmap", {})),
                    "id":        state["application_id"],
                },
            )

            # Update user application count
            await session.execute(
                text("UPDATE users SET applications_count = applications_count + 1 WHERE id = :id"),
                {"id": state["user_id"]},
            )

    except Exception as exc:  # noqa: BLE001
        log.error("node.store_results.db_error", error=str(exc))

    return {**state, "status": "complete"}
