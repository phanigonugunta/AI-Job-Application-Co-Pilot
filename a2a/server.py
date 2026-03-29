"""
a2a/server.py
A2A protocol server that exposes CrewAI specialist agents
as discoverable, task-capable endpoints.

Endpoints:
  GET  /.well-known/agent.json  → AgentCard discovery
  POST /a2a/task                → JSON-RPC 2.0 task dispatch
  GET  /health                  → liveness probe
"""
from __future__ import annotations

import os
import time

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from a2a.schemas import (
    A2ATaskRequest,
    AgentCard,
    SkillDefinition,
    TaskStatus,
    make_error_response,
    make_success_response,
)

load_dotenv()
log = structlog.get_logger()

app = FastAPI(
    title="Job Co-pilot A2A Server",
    description="Agent-to-Agent protocol server for CrewAI specialist agents.",
    version="1.0.0",
)

# ── Agent Card definition ─────────────────────────────────────────────────────

A2A_PORT = int(os.getenv("A2A_SERVER_PORT", "8002"))
BASE_URL = os.getenv("A2A_BASE_URL", f"http://localhost:{A2A_PORT}")

AGENT_CARD = AgentCard(
    name="Job Co-pilot Specialist Crew",
    description=(
        "A CrewAI multi-agent crew providing specialised job-application services: "
        "gap analysis, resume tailoring, interview prep, cold email writing, and "
        "learning roadmap generation."
    ),
    version="1.0.0",
    endpoint=BASE_URL,
    skills=[
        SkillDefinition(
            id="gap_analysis",
            name="Gap Analysis",
            description="Identify missing skills/experience vs. a job description.",
            input_schema={"resume_text": "str", "jd_text": "str"},
            output_schema={"missing_skills": "list", "present_skills": "list", "coverage_pct": "float"},
            tags=["analysis", "skills"],
        ),
        SkillDefinition(
            id="resume_tailor",
            name="Resume Tailoring",
            description="Rewrite resume sections to match JD keywords and requirements.",
            input_schema={"resume_text": "str", "jd_text": "str", "gap_report": "dict"},
            output_schema={"tailored_resume": "str"},
            tags=["writing", "resume"],
        ),
        SkillDefinition(
            id="interview_prep",
            name="Interview Preparation",
            description="Generate STAR-format interview questions tailored to the JD.",
            input_schema={"jd_text": "str", "gap_report": "dict"},
            output_schema={"questions": "list[dict]"},
            tags=["interview", "rag"],
        ),
        SkillDefinition(
            id="cold_email",
            name="Cold Email Writer",
            description="Write a personalized cold outreach email for a job opportunity.",
            input_schema={"resume_text": "str", "jd_text": "str", "company_name": "str"},
            output_schema={"email": "str"},
            tags=["email", "outreach"],
        ),
        SkillDefinition(
            id="roadmap",
            name="Learning Roadmap",
            description="Generate a 30/60/90-day skill development roadmap.",
            input_schema={"gap_report": "dict", "jd_text": "str"},
            output_schema={"day_30": "list", "day_60": "list", "day_90": "list"},
            tags=["learning", "planning"],
        ),
    ],
)


@app.get("/.well-known/agent.json", summary="A2A Agent Card discovery")
async def get_agent_card():
    return AGENT_CARD.model_dump(mode="json")


# ── Task dispatcher ───────────────────────────────────────────────────────────

@app.post("/a2a/task", summary="Submit a task for a specialist agent")
async def handle_task(request: Request):
    body = await request.json()

    try:
        rpc_request = A2ATaskRequest(**body)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(
            {"jsonrpc": "2.0", "error": {"code": -32600, "message": str(exc)}, "id": body.get("id")},
            status_code=400,
        )

    skill    = rpc_request.params.skill
    payload  = rpc_request.params.payload
    task_id  = rpc_request.params.task_id
    req_id   = rpc_request.id

    log.info("a2a.server.task_received", skill=skill, task_id=task_id)
    t0 = time.monotonic()

    try:
        result = await _dispatch(skill, payload)
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        log.info("a2a.server.task_complete", skill=skill, task_id=task_id, duration_ms=elapsed_ms)
        response = make_success_response(req_id, task_id, skill, result)

    except Exception as exc:  # noqa: BLE001
        log.error("a2a.server.task_error", skill=skill, task_id=task_id, error=str(exc))
        response = make_error_response(req_id, task_id, skill, str(exc))

    return JSONResponse(response.model_dump(mode="json"))


async def _dispatch(skill: str, payload: dict):
    """Route an A2A task to the correct CrewAI crew runner."""
    from agents.crew import run_crew_task
    return await run_crew_task(skill=skill, payload=payload)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "a2a_server", "skills": [s.id for s in AGENT_CARD.skills]}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("a2a.server:app", host="0.0.0.0", port=A2A_PORT, reload=True)
