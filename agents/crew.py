"""
agents/crew.py
CrewAI crew orchestrator — routes A2A skill requests to the correct agent.
Called by the A2A server's _dispatch() function.
"""
from __future__ import annotations

import asyncio
from typing import Any

import structlog

log = structlog.get_logger()

# ── Skill → runner mapping ────────────────────────────────────────────────────

SKILL_MAP: dict[str, Any] = {}


def _register_skills():
    """Lazily import runners to avoid circular imports at module load time."""
    from agents.gap_analysis import run_gap_analysis
    from agents.resume_tailor import run_resume_tailor
    from agents.interview_prep import run_interview_prep
    from agents.cold_email import run_cold_email
    from agents.roadmap import run_roadmap

    SKILL_MAP.update(
        {
            "gap_analysis": run_gap_analysis,
            "resume_tailor": run_resume_tailor,
            "interview_prep": run_interview_prep,
            "cold_email": run_cold_email,
            "roadmap": run_roadmap,
        }
    )


async def run_crew_task(skill: str, payload: dict) -> Any:
    """
    Route an incoming A2A skill request to the correct CrewAI runner.
    All runners are async coroutines that take unpacked payload kwargs.
    """
    if not SKILL_MAP:
        _register_skills()

    runner = SKILL_MAP.get(skill)
    if runner is None:
        raise ValueError(f"Unknown skill: '{skill}'. Available: {list(SKILL_MAP.keys())}")

    log.info("crew.dispatch", skill=skill, payload_keys=list(payload.keys()))
    return await runner(**payload)
