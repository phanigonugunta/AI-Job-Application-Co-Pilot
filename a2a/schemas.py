"""
a2a/schemas.py
Google A2A Protocol data schemas.
Implements: AgentCard, A2ATaskRequest, A2ATaskResponse
as Pydantic v2 models for strict validation and JSON serialization.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


# ── AgentCard ─────────────────────────────────────────────────────────────────

class SkillDefinition(BaseModel):
    """Describes a single capability exposed by the agent."""
    id: str                        # e.g. "gap_analysis"
    name: str                      # e.g. "Gap Analysis"
    description: str
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)


class AgentCard(BaseModel):
    """
    Self-describing metadata document served at /.well-known/agent.json
    Enables A2A client discovery without prior configuration.
    """
    name: str
    description: str
    version: str = "1.0.0"
    endpoint: str                       # Base URL of the A2A server
    protocol: str = "a2a/1.0"
    skills: List[SkillDefinition] = Field(default_factory=list)
    auth: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ── Task lifecycle ─────────────────────────────────────────────────────────────

class TaskStatus(str, Enum):
    SUBMITTED  = "submitted"
    WORKING    = "working"
    COMPLETED  = "completed"
    FAILED     = "failed"
    CANCELED   = "canceled"


class ArtifactType(str, Enum):
    TEXT      = "text"
    JSON      = "json"
    FILE_PATH = "file_path"


class A2AArtifact(BaseModel):
    """A structured output artifact produced by the agent."""
    type: ArtifactType = ArtifactType.TEXT
    name: str
    content: Any                        # str for TEXT, dict for JSON, str path for FILE_PATH
    mime_type: Optional[str] = None


# ── Request / Response ─────────────────────────────────────────────────────────

class A2ATaskRequest(BaseModel):
    """
    JSON-RPC 2.0 task request sent by the LangGraph client to the A2A server.
    """
    jsonrpc: str = "2.0"
    method: str = "tasks/send"
    id: str = Field(default_factory=lambda: str(uuid4()))
    params: "A2ATaskParams"


class A2ATaskParams(BaseModel):
    task_id: str = Field(default_factory=lambda: str(uuid4()))
    skill: str                          # must match a SkillDefinition.id
    payload: Dict[str, Any]             # skill-specific input data
    sender_agent: str = "langgraph_orchestrator"
    context: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class A2ATaskResponse(BaseModel):
    """
    JSON-RPC 2.0 task response returned by the A2A server.
    """
    jsonrpc: str = "2.0"
    id: str
    result: Optional["A2ATaskResult"] = None
    error: Optional[Dict[str, Any]] = None


class A2ATaskResult(BaseModel):
    task_id: str
    status: TaskStatus
    skill: str
    result: Any = None                  # Skill-specific structured result
    artifacts: List[A2AArtifact] = Field(default_factory=list)
    error_message: Optional[str] = None
    completed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_ms: Optional[int] = None


# Rebuild for forward references
A2ATaskRequest.model_rebuild()
A2ATaskResponse.model_rebuild()


# ── Convenience factory helpers ────────────────────────────────────────────────

def make_request(skill: str, payload: Dict[str, Any], sender: str = "langgraph_orchestrator") -> A2ATaskRequest:
    return A2ATaskRequest(
        params=A2ATaskParams(skill=skill, payload=payload, sender_agent=sender)
    )


def make_success_response(request_id: str, task_id: str, skill: str, result: Any) -> A2ATaskResponse:
    return A2ATaskResponse(
        id=request_id,
        result=A2ATaskResult(task_id=task_id, status=TaskStatus.COMPLETED, skill=skill, result=result),
    )


def make_error_response(request_id: str, task_id: str, skill: str, error: str) -> A2ATaskResponse:
    return A2ATaskResponse(
        id=request_id,
        result=A2ATaskResult(
            task_id=task_id, status=TaskStatus.FAILED, skill=skill, error_message=error
        ),
    )
