"""
agents/roadmap.py
Roadmap CrewAI agent — generates a 30/60/90-day skill development plan.
"""
from __future__ import annotations

import json
import re

from crewai import Agent, Task, Crew, Process
from crewai.llm import LLM


def create_roadmap_agent() -> Agent:
    return Agent(
        role="Career Development & Learning Strategist",
        goal=(
            "Create a realistic, actionable 30/60/90-day learning roadmap that closes "
            "the skill gap between the candidate's current profile and the target role."
        ),
        backstory=(
            "You are a senior L&D specialist and ex-engineering manager who has mentored "
            "200+ engineers into senior roles. You create learning paths that are specific, "
            "time-boxed, and tied to measurable outcomes — not vague advice."
        ),
        llm=LLM(model="openrouter/openai/gpt-4o-mini"),
        verbose=False,
        allow_delegation=False,
    )


def create_roadmap_task(agent: Agent, gap_report: dict, jd_text: str) -> Task:
    missing = [
        f"{s.get('skill', '')} ({s.get('importance', 'medium')} priority)"
        for s in gap_report.get("missing_skills", [])
    ]
    missing_str = "\n".join(f"  - {s}" for s in missing[:8]) or "  - None identified"

    return Task(
        description=(
            f"Create a 30/60/90-day learning roadmap for a job applicant.\n\n"
            f"TARGET ROLE CONTEXT:\n{jd_text[:1000]}\n\n"
            f"SKILL GAPS TO ADDRESS:\n{missing_str}\n\n"
            "For each time period, provide 3-5 specific, actionable items:\n"
            "- Specific courses/resources (with platform names)\n"
            "- Projects to build for portfolio\n"
            "- Skills to practice\n"
            "- Milestones to hit\n\n"
            "Return ONLY valid JSON:\n"
            "{\n"
            '  "goal": "One-sentence role goal",\n'
            '  "day_30": [\n'
            '    {"action": "...", "resource": "...", "outcome": "...", "hours": 10}\n'
            "  ],\n"
            '  "day_60": [...],\n'
            '  "day_90": [...],\n'
            '  "success_metrics": ["..."],\n'
            '  "quick_wins": ["..."]  \n'
            "}"
        ),
        agent=agent,
        expected_output="A JSON object with day_30, day_60, day_90 arrays and success_metrics.",
    )


async def run_roadmap(gap_report: dict, jd_text: str) -> dict:
    agent = create_roadmap_agent()
    task  = create_roadmap_task(agent, gap_report, jd_text)
    crew  = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)

    raw       = crew.kickoff()
    output_str = str(raw)

    match = re.search(r"\{.*\}", output_str, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    return {
        "goal": "Achieve target role readiness",
        "day_30": [], "day_60": [], "day_90": [],
        "success_metrics": [],
        "quick_wins": [],
        "raw": output_str,
    }
