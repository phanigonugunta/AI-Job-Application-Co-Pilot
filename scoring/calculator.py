"""
scoring/calculator.py
4-dimension weighted scoring system for resume ↔ job-description fit.

Dimensions
──────────
  Match      (40%)  – cosine similarity between resume & JD embeddings
  Quality    (25%)  – LLM rubric evaluation of the resume's writing quality
  Readiness  (20%)  – gap coverage % (present_skills / total_required_skills)
  Strength   (15%)  – keyword density + action-verb density
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, asdict
from typing import List, Optional

from dotenv import load_dotenv
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_random_exponential

from scoring.embeddings import cosine_similarity, normalize_similarity

load_dotenv()

_client: AsyncOpenAI | None = None

# ── Action verbs commonly associated with strong resumes ──────────────────────
ACTION_VERBS: set[str] = {
    "achieved", "built", "created", "delivered", "designed", "developed",
    "drove", "engineered", "established", "generated", "implemented",
    "improved", "increased", "launched", "led", "managed", "optimized",
    "orchestrated", "reduced", "scaled", "shipped", "spearheaded",
    "streamlined", "transformed",
}

# ── Scoring weights (overridable via env) ─────────────────────────────────────
W_MATCH     = float(os.getenv("WEIGHT_MATCH",     "0.40"))
W_QUALITY   = float(os.getenv("WEIGHT_QUALITY",   "0.25"))
W_READINESS = float(os.getenv("WEIGHT_READINESS", "0.20"))
W_STRENGTH  = float(os.getenv("WEIGHT_STRENGTH",  "0.15"))


@dataclass
class ScoringResult:
    match_score:     float  # 0.0 – 1.0
    quality_score:   float
    readiness_score: float
    strength_score:  float
    composite_score: float
    breakdown: dict         # human-readable breakdown for the UI

    def to_dict(self) -> dict:
        return asdict(self)


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=os.environ.get("OPENROUTER_API_KEY", ""),
            base_url="https://openrouter.ai/api/v1"
        )
    return _client


# ── Individual dimension scorers ──────────────────────────────────────────────

def score_match(resume_embedding: List[float], jd_embedding: List[float]) -> float:
    """Cosine similarity between resume and JD embeddings, mapped to [0, 1]."""
    raw_sim = cosine_similarity(resume_embedding, jd_embedding)
    return round(normalize_similarity(raw_sim), 4)


def score_readiness(gap_report: dict) -> float:
    """
    Coverage percentage from the GapAnalysisAgent output.
    gap_report = {missing_skills: [...], present_skills: [...], coverage_pct: float}
    """
    coverage = gap_report.get("coverage_pct", 0.0)
    return round(min(max(float(coverage) / 100.0, 0.0), 1.0), 4)


def score_strength(resume_text: str, jd_text: str) -> float:
    """
    Keyword density: fraction of JD keywords found in resume (0–0.5 weight)
    + action verb density: fraction of sentences starting with action verbs (0–0.5 weight)
    """
    resume_lower = resume_text.lower()
    jd_lower     = jd_text.lower()

    # Extract meaningful words from JD (length > 3, alpha only)
    jd_words = {w for w in re.findall(r"\b[a-z]{4,}\b", jd_lower)}
    if jd_words:
        matched = sum(1 for w in jd_words if w in resume_lower)
        keyword_density = matched / len(jd_words)
    else:
        keyword_density = 0.0

    # Action verb density
    sentences = re.split(r"[.\n]", resume_text)
    sentences = [s.strip() for s in sentences if s.strip()]
    if sentences:
        action_count = sum(
            1 for s in sentences
            if s.split()[0].lower() in ACTION_VERBS if s.split()
        )
        verb_density = action_count / len(sentences)
    else:
        verb_density = 0.0

    strength = (keyword_density * 0.5) + (verb_density * 0.5)
    return round(min(strength, 1.0), 4)


@retry(wait=wait_random_exponential(min=1, max=20), stop=stop_after_attempt(3))
async def score_quality(resume_text: str) -> float:
    """
    LLM rubric-based quality scorer.
    Returns a 0.0–1.0 float representing the resume's writing quality.
    Criteria: clarity, quantification, relevance, formatting signals.
    """
    prompt = (
        "You are a professional resume evaluator. Score the following resume on a "
        "scale of 0 to 10 based on these criteria:\n"
        "1. Clarity and conciseness of language\n"
        "2. Quantification of achievements (numbers, percentages, impact)\n"
        "3. Relevance and specificity of content\n"
        "4. Professional language and action verbs\n\n"
        "Respond with ONLY a single integer between 0 and 10. No explanation.\n\n"
        f"RESUME:\n{resume_text[:3000]}"
    )

    response = await _get_client().chat.completions.create(
        model="openai/gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        max_tokens=5,
    )
    raw = response.choices[0].message.content.strip()
    try:
        score = int(re.search(r"\d+", raw).group())
        return round(min(max(score / 10.0, 0.0), 1.0), 4)
    except (AttributeError, ValueError):
        return 0.5  # neutral fallback


# ── Main scoring function ─────────────────────────────────────────────────────

async def calculate_scores(
    resume_text: str,
    jd_text: str,
    resume_embedding: List[float],
    jd_embedding: List[float],
    gap_report: Optional[dict] = None,
) -> ScoringResult:
    """
    Compute all 4 dimensions and return a ScoringResult with the composite score.
    """
    match     = score_match(resume_embedding, jd_embedding)
    quality   = await score_quality(resume_text)
    readiness = score_readiness(gap_report or {"coverage_pct": 50})
    strength  = score_strength(resume_text, jd_text)

    composite = round(
        (match     * W_MATCH)   +
        (quality   * W_QUALITY) +
        (readiness * W_READINESS) +
        (strength  * W_STRENGTH),
        4,
    )

    breakdown = {
        "match":       {"score": match,     "weight": W_MATCH,     "weighted": round(match * W_MATCH, 4)},
        "quality":     {"score": quality,   "weight": W_QUALITY,   "weighted": round(quality * W_QUALITY, 4)},
        "readiness":   {"score": readiness, "weight": W_READINESS, "weighted": round(readiness * W_READINESS, 4)},
        "strength":    {"score": strength,  "weight": W_STRENGTH,  "weighted": round(strength * W_STRENGTH, 4)},
    }

    return ScoringResult(
        match_score=match,
        quality_score=quality,
        readiness_score=readiness,
        strength_score=strength,
        composite_score=composite,
        breakdown=breakdown,
    )
