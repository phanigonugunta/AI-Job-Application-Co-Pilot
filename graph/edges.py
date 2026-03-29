"""
graph/edges.py
Conditional edge logic for the LangGraph workflow.
"""
from __future__ import annotations

from graph.state import AppState


def route_after_hitl(state: AppState) -> str:
    """
    After the human review interrupt:
    - If approved → proceed to cold_email generation
    - If not approved (retry) → loop back to resume_tailor (up to 3 retries)
    """
    if state.get("human_approved", False):
        return "cold_email_node"

    retry_count = state.get("retry_count", 0)
    if retry_count >= 3:
        # Force-approve after 3 failed retries to avoid infinite loops
        return "cold_email_node"

    return "resume_tailor_node"


def route_after_analyze(state: AppState) -> str:
    """Always proceed to gap analysis after scoring."""
    return "gap_analysis_node"
