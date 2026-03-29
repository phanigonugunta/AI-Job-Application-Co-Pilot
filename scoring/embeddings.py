"""
scoring/embeddings.py
Embedding generation via OpenAI text-embedding-3-small
and cosine similarity utilities.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import List

import numpy as np
from dotenv import load_dotenv
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_random_exponential

load_dotenv()

EMBEDDING_MODEL = "openai/text-embedding-3-small"
EMBEDDING_DIM = 1536

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=os.environ.get("OPENROUTER_API_KEY", ""),
            base_url="https://openrouter.ai/api/v1"
        )
    return _client


@retry(wait=wait_random_exponential(min=1, max=20), stop=stop_after_attempt(3))
async def get_embedding(text: str) -> List[float]:
    """
    Embed a text string using text-embedding-3-small.
    Returns a 1536-dimensional float list.
    Retries up to 3 times with exponential backoff on rate-limit errors.
    """
    text = text.strip().replace("\n", " ")
    if not text:
        return [0.0] * EMBEDDING_DIM

    response = await _get_client().embeddings.create(
        input=text,
        model=EMBEDDING_MODEL,
    )
    return response.data[0].embedding


async def get_embeddings_batch(texts: List[str]) -> List[List[float]]:
    """
    Embed multiple texts in a single API call (up to 2048 tokens each).
    More efficient than calling get_embedding() in a loop.
    """
    cleaned = [t.strip().replace("\n", " ") or " " for t in texts]
    response = await _get_client().embeddings.create(
        input=cleaned,
        model=EMBEDDING_MODEL,
    )
    # API returns results in order
    return [item.embedding for item in sorted(response.data, key=lambda x: x.index)]


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """
    Compute cosine similarity between two embedding vectors.
    Returns a value in [-1, 1]; typically [0, 1] for embeddings.
    """
    vec_a = np.array(a, dtype=np.float32)
    vec_b = np.array(b, dtype=np.float32)

    norm_a = np.linalg.norm(vec_a)
    norm_b = np.linalg.norm(vec_b)

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


def normalize_similarity(sim: float) -> float:
    """
    Map cosine similarity from [-1,1] to [0,1].
    """
    return (sim + 1.0) / 2.0
