-- ============================================================
-- AI Job Application Co-pilot — Database Schema
-- PostgreSQL 16 + pgvector
-- ============================================================

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── Users ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    full_name       TEXT,
    -- Adaptive skill weight vector updated from application outcomes
    -- Dimensions mirror text-embedding-3-small (1536-d)
    skill_weight_vector vector(1536),
    applications_count  INT DEFAULT 0,
    offers_count        INT DEFAULT 0,
    interviews_count    INT DEFAULT 0,
    rejections_count    INT DEFAULT 0,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

-- HNSW index for fast approximate nearest-neighbour on skill vectors
CREATE INDEX IF NOT EXISTS idx_users_skill_vec
    ON users
    USING hnsw (skill_weight_vector vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- ── Resumes ──────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS resumes (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    raw_text    TEXT NOT NULL,
    -- Semantic embedding of the full resume text (text-embedding-3-small)
    embedding   vector(1536),
    version     INT DEFAULT 1,
    filename    TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_resumes_embedding
    ON resumes
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_resumes_user_id ON resumes(user_id);

-- ── Job Applications ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS job_applications (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    resume_id           UUID REFERENCES resumes(id),
    company_name        TEXT,
    job_title           TEXT,
    jd_text             TEXT NOT NULL,
    -- Semantic embedding of the job description
    jd_embedding        vector(1536),

    -- ── 4-dimension weighted scores (0.0 – 1.0) ──
    match_score         FLOAT,      -- 40% weight: cosine_sim(resume_emb, jd_emb)
    quality_score       FLOAT,      -- 25% weight: LLM rubric of resume quality
    readiness_score     FLOAT,      -- 20% weight: gap coverage percentage
    strength_score      FLOAT,      -- 15% weight: keyword density + action verbs
    composite_score     FLOAT,      -- weighted sum

    -- ── Agent outputs ─────────────────────────────
    gap_report          JSONB,      -- {missing_skills, present_skills, coverage_pct}
    tailored_resume     TEXT,       -- Human-approved tailored resume
    draft_tailored_resume TEXT,     -- Pre-approval draft (HITL stage)
    interview_questions JSONB,      -- [{question, framework, difficulty}]
    cold_email          TEXT,
    roadmap             JSONB,      -- {day_30: [], day_60: [], day_90: []}

    -- ── Lifecycle ─────────────────────────────────
    status              TEXT DEFAULT 'pending'
                        CHECK (status IN ('pending','analyzing','awaiting_review',
                                          'approved','complete','interview',
                                          'offer','rejected')),
    langgraph_thread_id TEXT,       -- for resuming HITL interrupt
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_applications_jd_embedding
    ON job_applications
    USING hnsw (jd_embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_applications_user_id    ON job_applications(user_id);
CREATE INDEX IF NOT EXISTS idx_applications_status     ON job_applications(status);
CREATE INDEX IF NOT EXISTS idx_applications_composite  ON job_applications(composite_score DESC);

-- ── Interview Patterns (RAG Knowledge Base) ──────────────────
CREATE TABLE IF NOT EXISTS interview_patterns (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role            TEXT,
    company         TEXT,
    question        TEXT NOT NULL,
    answer_framework TEXT,           -- e.g., "STAR", "CAR", "Problem-Solution"
    difficulty      TEXT DEFAULT 'medium'
                    CHECK (difficulty IN ('easy', 'medium', 'hard')),
    tags            TEXT[],
    embedding       vector(1536),    -- embedding of the question text
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_interview_patterns_embedding
    ON interview_patterns
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_interview_patterns_role ON interview_patterns(role);

-- ── Utility: auto-update updated_at ──────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER trigger_applications_updated_at
    BEFORE UPDATE ON job_applications
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ── Seed: sample interview patterns ──────────────────────────
INSERT INTO interview_patterns (role, question, answer_framework, difficulty, tags) VALUES
('Software Engineer', 'Tell me about a time you debugged a critical production issue.', 'STAR', 'hard', ARRAY['debugging','pressure','impact']),
('Software Engineer', 'Describe a project where you had to learn a new technology quickly.', 'STAR', 'medium', ARRAY['learning','adaptability']),
('Data Scientist', 'How would you handle a heavily imbalanced dataset?', 'Problem-Solution', 'hard', ARRAY['ml','data-prep','statistics']),
('Product Manager', 'How do you prioritize features when resources are constrained?', 'STAR', 'medium', ARRAY['prioritization','strategy']),
('General', 'Where do you see yourself in 5 years?', 'CAR', 'easy', ARRAY['career','goals'])
ON CONFLICT DO NOTHING;
