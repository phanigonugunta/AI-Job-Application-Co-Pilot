"""
agents/gap_analysis.py
GapAnalysis CrewAI agent — identifies missing vs present skills.
"""
from __future__ import annotations

from crewai import Agent, Task, Crew, Process
from crewai.llm import LLM


def create_gap_analysis_agent() -> Agent:
    return Agent(
        role="Senior Technical Recruiter & Skills Analyst",
        goal=(
            "Meticulously compare a candidate's resume against a job description "
            "and produce a precise, actionable gap analysis report."
        ),
        backstory=(
            "You have 15 years of experience screening engineering candidates for "
            "Fortune 500 companies. You excel at identifying both explicit and implicit "
            "skill requirements and translating them into actionable development plans."
        ),
        llm=LLM(model="openrouter/openai/gpt-4o-mini"),
        verbose=False,
        allow_delegation=False,
    )


def create_gap_analysis_task(agent: Agent, resume_text: str, jd_text: str) -> Task:
    return Task(
        description=(
            f"Analyze the following resume against the job description.\n\n"
            f"JOB DESCRIPTION:\n{jd_text}\n\n"
            f"RESUME:\n{resume_text}\n\n"
            "Instructions:\n"
            "1. List all technical and soft skills REQUIRED by the JD.\n"
            "2. Identify which required skills are PRESENT in the resume.\n"
            "3. Identify which required skills are MISSING from the resume.\n"
            "4. Calculate coverage_pct = (present_skills / total_required_skills) * 100.\n"
            "5. For each missing skill, briefly note why it matters.\n\n"
            "Return ONLY valid JSON in this exact format:\n"
            "{\n"
            '  "missing_skills": [{"skill": "...", "importance": "high|medium|low", "reason": "..."}],\n'
            '  "present_skills": [{"skill": "...", "evidence": "..."}],\n'
            '  "coverage_pct": 72.5,\n'
            '  "summary": "One-paragraph executive summary"\n'
            "}"
        ),
        agent=agent,
        expected_output="A valid JSON object with missing_skills, present_skills, coverage_pct, and summary.",
    )


async def run_gap_analysis(resume_text: str, jd_text: str) -> dict:
    """Entry-point called by the A2A dispatcher."""
    import json, re
    agent = create_gap_analysis_agent()
    task  = create_gap_analysis_task(agent, resume_text, jd_text)
    crew  = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)

    raw = crew.kickoff()
    output_str = str(raw)

    # Extract JSON from LLM response (handles markdown code fences)
    match = re.search(r"\{.*\}", output_str, re.DOTALL)
    if match:
        return json.loads(match.group())
    return {"missing_skills": [], "present_skills": [], "coverage_pct": 50.0, "summary": output_str}
