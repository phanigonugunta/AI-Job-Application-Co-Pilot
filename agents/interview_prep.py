"""
agents/interview_prep.py
InterviewPrep CrewAI agent — generates STAR-format interview questions.
Uses retrieved interview_patterns from Postgres as RAG context.
"""
from __future__ import annotations

import json

from crewai import Agent, Task, Crew, Process
from crewai.llm import LLM


def create_interview_prep_agent() -> Agent:
    return Agent(
        role="Senior Interview Coach & Hiring Manager",
        goal=(
            "Generate highly relevant, STAR-format interview questions that will "
            "genuinely prepare a candidate for success in the target role."
        ),
        backstory=(
            "You have conducted 1000+ technical and behavioural interviews at FAANG companies. "
            "You understand exactly what interviewers look for and how to help candidates "
            "structure memorable, impactful answers."
        ),
        llm=LLM(model="openrouter/openai/gpt-4o-mini"),
        verbose=False,
        allow_delegation=False,
    )


def create_interview_prep_task(
    agent: Agent, jd_text: str, gap_report: dict, rag_context: str = ""
) -> Task:
    missing = [s.get("skill", "") for s in gap_report.get("missing_skills", [])]
    focus_areas = ", ".join(missing[:5]) if missing else "core role competencies"

    rag_section = f"\nRELEVANT INTERVIEW PATTERNS FROM DATABASE:\n{rag_context}\n" if rag_context else ""

    return Task(
        description=(
            f"Generate a comprehensive interview preparation guide.\n"
            f"{rag_section}\n"
            f"JOB DESCRIPTION:\n{jd_text}\n\n"
            f"KEY SKILL GAPS TO ADDRESS: {focus_areas}\n\n"
            "Generate exactly 10 interview questions. For each:\n"
            "- 3 technical/role-specific questions\n"
            "- 4 behavioural (STAR) questions\n"
            "- 2 situational 'what would you do if...' questions\n"
            "- 1 strategic/leadership question\n\n"
            "Return ONLY valid JSON:\n"
            "[\n"
            "  {\n"
            '    "id": 1,\n'
            '    "type": "technical|behavioural|situational|strategic",\n'
            '    "difficulty": "easy|medium|hard",\n'
            '    "question": "...",\n'
            '    "why_asked": "...",\n'
            '    "answer_framework": "STAR|CAR|Problem-Solution|Narrative",\n'
            '    "sample_structure": "Situation→Task→Action→Result hint"\n'
            "  }\n"
            "]"
        ),
        agent=agent,
        expected_output="A JSON array of 10 interview question objects.",
    )


async def run_interview_prep(jd_text: str, gap_report: dict) -> dict:
    import re

    # Fetch RAG context from DB (best-effort)
    rag_context = await _fetch_rag_context(jd_text)

    agent = create_interview_prep_agent()
    task  = create_interview_prep_task(agent, jd_text, gap_report, rag_context)
    crew  = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)

    raw = crew.kickoff()
    output_str = str(raw)

    match = re.search(r"\[.*\]", output_str, re.DOTALL)
    if match:
        try:
            questions = json.loads(match.group())
            return {"questions": questions}
        except json.JSONDecodeError:
            pass

    return {"questions": [], "raw": output_str}


async def _fetch_rag_context(jd_text: str, top_k: int = 3) -> str:
    """RAG: retrieve similar interview patterns from Postgres using pgvector."""
    try:
        from scoring.embeddings import get_embedding
        from db.connection import get_session
        from sqlalchemy import text

        jd_embedding = await get_embedding(jd_text[:2000])
        embedding_str = "[" + ",".join(map(str, jd_embedding)) + "]"

        async with get_session() as session:
            result = await session.execute(
                text(
                    "SELECT question, answer_framework, role "
                    "FROM interview_patterns "
                    f"ORDER BY embedding <=> '{embedding_str}'::vector "
                    f"LIMIT {top_k}"
                )
            )
            rows = result.fetchall()

        if not rows:
            return ""
        return "\n".join(
            f"[{r.role or 'General'}] Q: {r.question} | Framework: {r.answer_framework}"
            for r in rows
        )
    except Exception:  # noqa: BLE001
        return ""  # graceful degradation — continue without RAG
