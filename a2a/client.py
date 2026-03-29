"""
a2a/client.py
A2A protocol client used by LangGraph nodes to dispatch tasks
to specialist CrewAI agents via the A2A server.
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, Optional

import httpx
import structlog
from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_random_exponential

from a2a.schemas import (
    A2ATaskRequest,
    A2ATaskResponse,
    AgentCard,
    make_request,
)

load_dotenv()
log = structlog.get_logger()

A2A_SERVER_URL = os.getenv("A2A_SERVER_URL", f"http://localhost:{os.getenv('A2A_SERVER_PORT', '8002')}")


class A2AClient:
    """
    Async A2A client that discovers agents and dispatches tasks.
    Implements: Agent Card discovery → task send → response parse.
    """

    def __init__(self, base_url: str = A2A_SERVER_URL, timeout: int = 120):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._agent_card: Optional[AgentCard] = None

    @retry(wait=wait_random_exponential(min=1, max=10), stop=stop_after_attempt(3))
    async def discover_agent(self) -> AgentCard:
        """Fetch and cache the Agent Card from /.well-known/agent.json."""
        if self._agent_card:
            return self._agent_card
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{self.base_url}/.well-known/agent.json")
            resp.raise_for_status()
            self._agent_card = AgentCard(**resp.json())
            log.info("a2a.client.discovered", agent=self._agent_card.name,
                     skills=[s.id for s in self._agent_card.skills])
            return self._agent_card

    @retry(wait=wait_random_exponential(min=1, max=20), stop=stop_after_attempt(3))
    async def send_task(
        self,
        skill: str,
        payload: Dict[str, Any],
        sender: str = "langgraph_orchestrator",
    ) -> A2ATaskResponse:
        """
        Send a task to the A2A server and return the parsed response.
        Raises httpx.HTTPError on network failures (retried automatically).
        """
        request = make_request(skill=skill, payload=payload, sender=sender)
        log.info("a2a.client.send_task", skill=skill, task_id=request.params.task_id)

        t0 = time.monotonic()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/a2a/task",
                json=request.model_dump(mode="json"),
                headers={"Content-Type": "application/json"},
            )
            resp.raise_for_status()

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        response = A2ATaskResponse(**resp.json())
        log.info("a2a.client.task_complete",
                 skill=skill, duration_ms=elapsed_ms,
                 status=response.result.status if response.result else "error")
        return response

    async def run_skill(self, skill: str, payload: Dict[str, Any]) -> Any:
        """
        Convenience wrapper: send a task and return just the result payload.
        Raises RuntimeError if the task failed.
        """
        response = await self.send_task(skill=skill, payload=payload)
        if response.error:
            raise RuntimeError(f"A2A task failed [{skill}]: {response.error}")
        if response.result and response.result.error_message:
            raise RuntimeError(f"Agent error [{skill}]: {response.result.error_message}")
        return response.result.result if response.result else None


# Singleton instance for use across graph nodes
a2a_client = A2AClient()
