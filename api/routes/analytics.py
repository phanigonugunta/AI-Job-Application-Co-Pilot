"""
api/routes/analytics.py
Analytics endpoints: skill weight trends and outcome history.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from api.models import AnalyticsOutcomeResponse
from db.connection import get_session

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/outcomes/{user_id}", response_model=AnalyticsOutcomeResponse)
async def get_outcomes(user_id: str):
    """Return outcome statistics and score history for a user."""
    async with get_session() as session:
        # User-level counters
        user_row = await session.execute(
            text(
                "SELECT applications_count, offers_count, interviews_count, rejections_count "
                "FROM users WHERE id = :id"
            ),
            {"id": user_id},
        )
        user = user_row.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Per-application score history
        hist_rows = await session.execute(
            text(
                "SELECT id, status, composite_score, company_name, job_title, created_at "
                "FROM job_applications WHERE user_id = :uid ORDER BY created_at DESC LIMIT 50"
            ),
            {"uid": user_id},
        )
        history = [
            {
                "id": str(r.id),
                "status": r.status,
                "composite_score": r.composite_score,
                "company_name": r.company_name,
                "job_title": r.job_title,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in hist_rows.fetchall()
        ]

        total = user.applications_count or 0
        pending = total - (user.interviews_count or 0) - (user.offers_count or 0) - (user.rejections_count or 0)
        avg = None
        if history:
            scores = [h["composite_score"] for h in history if h["composite_score"] is not None]
            avg = round(sum(scores) / len(scores), 4) if scores else None

    return AnalyticsOutcomeResponse(
        user_id=user_id,
        total=total,
        interviews=user.interviews_count or 0,
        offers=user.offers_count or 0,
        rejections=user.rejections_count or 0,
        pending=max(pending, 0),
        avg_composite=avg,
        score_history=history,
    )


@router.get("/skill-weights/{user_id}")
async def get_skill_weights(user_id: str):
    """
    Return the user's skill_weight_vector as a summary.
    (In production: project to top-N semantic dimensions with labels.)
    """
    async with get_session() as session:
        row = await session.execute(
            text("SELECT skill_weight_vector FROM users WHERE id = :id"),
            {"id": user_id},
        )
        r = row.fetchone()
    if not r:
        raise HTTPException(status_code=404, detail="User not found")

    vec = r.skill_weight_vector
    return {
        "user_id": user_id,
        "has_vector": vec is not None,
        "dimensions": len(vec) if vec else 0,
        "message": "Skill weight vector updated from successful applications (interview/offer outcomes).",
    }
