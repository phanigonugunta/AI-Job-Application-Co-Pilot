"""
graph/workflow.py
Compiles the LangGraph StateGraph with a human-in-the-loop interrupt.

Graph topology:
  START
    → ingest_node
    → analyze_node
    → gap_analysis_node
    → parallel_fork_node  (runs resume_tailor + interview_prep concurrently)
    → human_review_node   ← INTERRUPT HERE
    ↕ (conditional: approved or retry loop)
    → cold_email_node
    → roadmap_node
    → store_results_node
    → END
"""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from graph.state import AppState
from graph.nodes import (
    ingest_node,
    analyze_node,
    gap_analysis_node,
    parallel_fork_node,
    human_review_node,
    cold_email_node,
    roadmap_node,
    store_results_node,
)
from graph.edges import route_after_hitl

# ── Build graph ───────────────────────────────────────────────────────────────

def build_graph():
    builder = StateGraph(AppState)

    # Register nodes
    builder.add_node("ingest_node",        ingest_node)
    builder.add_node("analyze_node",       analyze_node)
    builder.add_node("gap_analysis_node",  gap_analysis_node)
    builder.add_node("parallel_fork_node", parallel_fork_node)
    builder.add_node("human_review_node",  human_review_node)
    builder.add_node("resume_tailor_node", parallel_fork_node)   # re-entry for retry loop
    builder.add_node("cold_email_node",    cold_email_node)
    builder.add_node("roadmap_node",       roadmap_node)
    builder.add_node("store_results_node", store_results_node)

    # Linear edges
    builder.add_edge(START,                 "ingest_node")
    builder.add_edge("ingest_node",         "analyze_node")
    builder.add_edge("analyze_node",        "gap_analysis_node")
    builder.add_edge("gap_analysis_node",   "parallel_fork_node")
    builder.add_edge("parallel_fork_node",  "human_review_node")

    # Conditional edge after HITL interrupt
    builder.add_conditional_edges(
        "human_review_node",
        route_after_hitl,
        {
            "cold_email_node":    "cold_email_node",
            "resume_tailor_node": "resume_tailor_node",  # retry loop
        },
    )

    # Retry loop: after re-tailor, go back to human review
    builder.add_edge("resume_tailor_node", "human_review_node")

    # Continue after HITL approval
    builder.add_edge("cold_email_node",    "roadmap_node")
    builder.add_edge("roadmap_node",       "store_results_node")
    builder.add_edge("store_results_node", END)

    # Memory-based checkpointer (swap for Postgres-backed in production)
    checkpointer = MemorySaver()

    return builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["human_review_node"],  # pause BEFORE entering HITL node
    )


# Singleton compiled graph
graph = build_graph()


# ── Public API ────────────────────────────────────────────────────────────────

async def run_workflow(initial_state: Dict[str, Any], thread_id: str) -> Dict[str, Any]:
    """
    Start the workflow from the beginning.
    Returns the graph state after the interrupt (at human_review_node).
    """
    config = {"configurable": {"thread_id": thread_id}}
    final_state = await graph.ainvoke(initial_state, config=config)
    return final_state


async def resume_workflow(
    thread_id: str,
    human_approved: bool,
    human_edits: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resume a paused workflow after human review.
    Injects: human_approved and optional human_edits into state,
    then continues graph execution from the interrupt point.
    """
    config = {"configurable": {"thread_id": thread_id}}

    # Retrieve current state snapshot
    snapshot = await graph.aget_state(config)
    current = dict(snapshot.values)

    retry_count = current.get("retry_count", 0)
    if not human_approved:
        retry_count += 1

    # Update state with human decision
    update = {
        "human_approved": human_approved,
        "human_edits": human_edits or "",
        "retry_count": retry_count,
    }
    if human_approved and human_edits:
        update["tailored_resume"] = human_edits

    await graph.aupdate_state(config, update)

    # Resume execution
    final_state = await graph.ainvoke(None, config=config)
    return final_state


async def get_workflow_state(thread_id: str) -> Optional[Dict[str, Any]]:
    """Return the current state of a workflow thread."""
    config = {"configurable": {"thread_id": thread_id}}
    try:
        snapshot = await graph.aget_state(config)
        return dict(snapshot.values) if snapshot else None
    except Exception:  # noqa: BLE001
        return None
