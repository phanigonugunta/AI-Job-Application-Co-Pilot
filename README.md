# AI Job Application Co-pilot

A full-stack, multi-agent AI system that ingests your resume and a job description and produces a **tailored resume**, **match score**, **interview Q&A**, **cold outreach email**, and a **30/60/90-day learning roadmap** — with human-in-the-loop editing and adaptive skill memory.

---

## 🏗️ Architecture

```
Streamlit UI (8501)
      │  HTTP
FastAPI Backend (8000)
      │  LangGraph StateGraph (stateful, interrupt-capable)
      │
      ├──► MCP Server (8001) ─── web scraping / PDF parsing
      │
      └──► A2A Server (8002) ─── CrewAI Specialist Crew
                │
                ├── GapAnalyzer       → skill gap report + coverage %
                ├── ResumeTailor      → ATS-optimised tailored resume
                ├── InterviewCoach    → 10 STAR-format questions (RAG)
                ├── ColdEmailWriter   → personalised outreach email
                └── RoadmapPlanner    → 30/60/90-day skill roadmap

PostgreSQL 16 + pgvector (5432)
  ├── users           (skill_weight_vector HNSW)
  ├── resumes         (embedding HNSW)
  ├── job_applications (jd_embedding HNSW + 4-dim scores)
  └── interview_patterns (embedding HNSW — RAG knowledge base)
```

---

## 📁 Folder Structure

```
Job Co-pilot/
├── agents/              # CrewAI specialist agents
│   ├── gap_analysis.py
│   ├── resume_tailor.py
│   ├── interview_prep.py
│   ├── cold_email.py
│   ├── roadmap.py
│   └── crew.py          # A2A skill router
├── graph/               # LangGraph workflow
│   ├── state.py         # TypedDict state schema
│   ├── nodes.py         # 9 node functions
│   ├── edges.py         # conditional HITL routing
│   └── workflow.py      # compiled graph + public API
├── scoring/             # Embedding + scoring engine
│   ├── embeddings.py    # text-embedding-3-small
│   └── calculator.py    # 4-dimension weighted scores
├── a2a/                 # Google A2A Protocol layer
│   ├── schemas.py       # AgentCard, A2ATaskRequest/Response
│   ├── client.py        # async A2A client (used by nodes)
│   └── server.py        # JSON-RPC 2.0 FastAPI server
├── mcp_server/          # Model Context Protocol server
│   ├── tools.py         # scrape_url, read_pdf, save_artifact
│   └── server.py        # JSON-RPC 2.0 FastAPI server
├── db/
│   ├── schema.sql       # tables + HNSW indexes + seed data
│   └── connection.py    # async SQLAlchemy engine
├── api/                 # FastAPI backend
│   ├── main.py
│   ├── models.py
│   └── routes/
│       ├── applications.py
│       └── analytics.py
├── ui/                  # Streamlit dashboard
│   ├── app.py
│   └── pages/
│       ├── submit.py
│       ├── results.py
│       └── analytics.py
├── docker-compose.yml
├── .env.example
├── requirements.txt
└── README.md
```

---

## 🚀 Quick Start

### 1. Prerequisites

- Docker Desktop running
- Python 3.11+
- An OpenAI API key

### 2. Setup

```bash
# Clone / open the project folder
cd "Job Co-pilot"

# Copy and fill in env vars
cp .env.example .env
# Edit .env → set OPENAI_API_KEY=sk-...

# Start PostgreSQL + pgvector
docker-compose up -d

# Install Python dependencies
pip install -r requirements.txt
```

### 3. Start all services

Open four terminals:

```bash
# Terminal 1 — MCP Server
uvicorn mcp_server.server:app --port 8001

# Terminal 2 — A2A Server (CrewAI)
uvicorn a2a.server:app --port 8002

# Terminal 3 — FastAPI Backend
uvicorn api.main:app --port 8000 --reload

# Terminal 4 — Streamlit UI
streamlit run ui/app.py --server.port 8501
```

Open **http://localhost:8501** in your browser.

---

## 🔄 LangGraph Workflow

```
START
  → ingest_node          (embed resume, create DB record)
  → analyze_node         (embed JD, compute preliminary 4-dim scores)
  → gap_analysis_node    (CrewAI GapAnalyzer via A2A, update readiness score)
  → parallel_fork_node   (ResumeTailor ‖ InterviewPrep — concurrent A2A calls)
  ⏸ human_review_node    ← INTERRUPT — user edits & approves resume in UI
  → cold_email_node      (CrewAI ColdEmailWriter via A2A)
  → roadmap_node         (CrewAI RoadmapPlanner via A2A)
  → store_results_node   (persist all outputs, update skill_weight_vector)
  → END
```

Human-in-the-loop: after `parallel_fork_node`, the graph **pauses**. The Streamlit UI shows the draft tailored resume. When the user clicks **Approve**, the FastAPI `/applications/{id}/approve` endpoint resumes the graph.

---

## 📊 4-Dimension Scoring

| Dimension  | Weight | Method |
|------------|--------|--------|
| **Match**     | 40% | `cosine_similarity(resume_emb, jd_emb)` |
| **Quality**   | 25% | LLM rubric (GPT-4o-mini rates 0–10) |
| **Readiness** | 20% | Gap coverage % from GapAnalyzer |
| **Strength**  | 15% | JD keyword density + action verb density |

---

## 🌐 A2A Message Schemas

### AgentCard (served at `GET http://localhost:8002/.well-known/agent.json`)

```json
{
  "name": "Job Co-pilot Specialist Crew",
  "version": "1.0.0",
  "endpoint": "http://localhost:8002",
  "protocol": "a2a/1.0",
  "skills": [
    { "id": "gap_analysis",  "name": "Gap Analysis",      "tags": ["analysis","skills"] },
    { "id": "resume_tailor", "name": "Resume Tailoring",  "tags": ["writing","resume"] },
    { "id": "interview_prep","name": "Interview Prep",    "tags": ["interview","rag"] },
    { "id": "cold_email",    "name": "Cold Email Writer", "tags": ["email","outreach"] },
    { "id": "roadmap",       "name": "Learning Roadmap",  "tags": ["learning","planning"] }
  ]
}
```

### Task Request (`POST /a2a/task`)

```json
{
  "jsonrpc": "2.0",
  "method": "tasks/send",
  "id": "<uuid>",
  "params": {
    "task_id": "<uuid>",
    "skill": "gap_analysis",
    "payload": { "resume_text": "...", "jd_text": "..." },
    "sender_agent": "langgraph_orchestrator"
  }
}
```

### Task Response

```json
{
  "jsonrpc": "2.0",
  "id": "<uuid>",
  "result": {
    "task_id": "<uuid>",
    "status": "completed",
    "skill": "gap_analysis",
    "result": {
      "missing_skills": [{"skill": "Kubernetes", "importance": "high", "reason": "..."}],
      "present_skills":  [{"skill": "Python",    "evidence": "..."}],
      "coverage_pct": 72.5,
      "summary": "..."
    }
  }
}
```

---

## 🧠 Adaptive Memory

When you record an outcome (interview / offer / rejection) via the UI or `PATCH /applications/{id}/outcome`:

- **Interview / Offer** → the JD embedding is averaged into the user's `skill_weight_vector`, reinforcing the skills associated with successful applications.
- **Rejection** → counters updated; vector unchanged (avoids reinforcing failure patterns).

Future scoring can use `skill_weight_vector` to personalise match scores per user.

---

## 📡 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/applications/submit` | Start workflow (async) |
| `GET`  | `/applications/{id}/status` | Poll workflow status |
| `GET`  | `/applications/{id}/results` | Get all agent outputs |
| `POST` | `/applications/{id}/approve` | Resume HITL interrupt |
| `PATCH`| `/applications/{id}/outcome` | Record real-world outcome |
| `GET`  | `/analytics/outcomes/{user_id}` | Score + outcome history |
| `GET`  | `/analytics/skill-weights/{user_id}` | Skill weight vector info |
| `GET`  | `/health` | Liveness + DB check |

---

## 🛠️ Environment Variables

See `.env.example` for the full list. Key variables:

```env
OPENAI_API_KEY=sk-...
DATABASE_URL=postgresql+asyncpg://jobcopilot:jobcopilot_secret@localhost:5432/jobcopilot_db
FASTAPI_PORT=8000
MCP_SERVER_PORT=8001
A2A_SERVER_PORT=8002
WEIGHT_MATCH=0.40
WEIGHT_QUALITY=0.25
WEIGHT_READINESS=0.20
WEIGHT_STRENGTH=0.15
```
