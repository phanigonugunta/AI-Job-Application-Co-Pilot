"""
agents/cold_email.py
ColdEmail CrewAI agent — writes personalised cold outreach emails.
"""
from __future__ import annotations

from crewai import Agent, Task, Crew, Process
from crewai.llm import LLM


def create_cold_email_agent() -> Agent:
    return Agent(
        role="Business Development & Cold Outreach Specialist",
        goal=(
            "Write a compelling, personalised cold email that gets a response "
            "from hiring managers and recruiters."
        ),
        backstory=(
            "You are a growth hacker and career coach who has helped 500+ professionals "
            "land interviews at dream companies through cold outreach. Your emails have a "
            "35%+ response rate because they are specific, value-driven, and concise."
        ),
        llm=LLM(model="openrouter/openai/gpt-4o-mini"),
        verbose=False,
        allow_delegation=False,
    )


def create_cold_email_task(
    agent: Agent, resume_text: str, jd_text: str, company_name: str = "the company"
) -> Task:
    return Task(
        description=(
            f"Write a personalised cold outreach email for a job application.\n\n"
            f"COMPANY: {company_name}\n\n"
            f"JOB DESCRIPTION:\n{jd_text[:1500]}\n\n"
            f"CANDIDATE BACKGROUND (from resume):\n{resume_text[:1500]}\n\n"
            "Requirements for the email:\n"
            "1. Subject line: compelling, specific, <10 words.\n"
            "2. Opening: mention something specific about the company/role (not generic).\n"
            "3. Value proposition: 2-3 sentences on why the candidate is uniquely suited.\n"
            "4. Social proof: 1 quantified achievement relevant to the role.\n"
            "5. Call to action: soft ask for a 15-min call.\n"
            "6. Total length: 150-200 words (excluding subject line).\n"
            "7. Tone: professional yet warm — NOT robotic.\n\n"
            "Return the email in this format:\n"
            "Subject: [subject line]\n\n"
            "[email body]"
        ),
        agent=agent,
        expected_output="A complete cold email with subject line and body.",
    )


async def run_cold_email(resume_text: str, jd_text: str, company_name: str = "") -> dict:
    agent = create_cold_email_agent()
    task  = create_cold_email_task(agent, resume_text, jd_text, company_name or "the company")
    crew  = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
    raw   = crew.kickoff()
    return {"email": str(raw).strip()}
