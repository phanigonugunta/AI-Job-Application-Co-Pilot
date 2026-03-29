"""
agents/resume_tailor.py
ResumeTailor CrewAI agent — rewrites resume to match JD keywords.
"""
from __future__ import annotations

from crewai import Agent, Task, Crew, Process
from crewai.llm import LLM


def create_resume_tailor_agent() -> Agent:
    return Agent(
        role="Expert Resume Writer & Career Coach",
        goal=(
            "Rewrite the candidate's resume to maximally align with the target job description "
            "while preserving authenticity and factual accuracy."
        ),
        backstory=(
            "You are a certified professional resume writer (CPRW) with 10+ years of experience "
            "helping candidates land roles at top-tier tech companies. You know ATS systems deeply "
            "and excel at weaving JD keywords naturally into bullet points."
        ),
        llm=LLM(model="openrouter/openai/gpt-4o"),
        verbose=False,
        allow_delegation=False,
    )


def create_resume_tailor_task(
    agent: Agent, resume_text: str, jd_text: str, gap_report: dict
) -> Task:
    missing = [s.get("skill", "") for s in gap_report.get("missing_skills", [])]
    missing_str = ", ".join(missing) if missing else "none identified"

    return Task(
        description=(
            f"Tailor the following resume for the job description below.\n\n"
            f"MISSING SKILLS TO INCORPORATE (if genuinely applicable):\n{missing_str}\n\n"
            f"JOB DESCRIPTION:\n{jd_text}\n\n"
            f"ORIGINAL RESUME:\n{resume_text}\n\n"
            "Instructions:\n"
            "1. Rewrite EVERY bullet point to be more impactful (use action verbs, add metrics).\n"
            "2. Naturally incorporate JD keywords without keyword stuffing.\n"
            "3. Reorder sections if it benefits the target role.\n"
            "4. Keep ALL experience truthful — do NOT invent achievements.\n"
            "5. DO NOT add skills the candidate clearly does not have.\n"
            "6. Output the complete tailored resume as plain text (no JSON, no markdown headers).\n\n"
            "Return ONLY the tailored resume text."
        ),
        agent=agent,
        expected_output="A complete, ATS-optimised tailored resume as plain text.",
    )


async def run_resume_tailor(resume_text: str, jd_text: str, gap_report: dict) -> dict:
    agent = create_resume_tailor_agent()
    task  = create_resume_tailor_task(agent, resume_text, jd_text, gap_report)
    crew  = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
    raw   = crew.kickoff()
    return {"tailored_resume": str(raw).strip()}
