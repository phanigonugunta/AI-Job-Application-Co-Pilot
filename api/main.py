"""
api/main.py
FastAPI application entry point with lifespan, CORS, and route registration.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

import structlog
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from db.connection import check_connection
from api.routes.applications import router as applications_router
from api.routes.analytics import router as analytics_router

load_dotenv()
log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    log.info("api.startup")
    db_ok = await check_connection()
    if db_ok:
        log.info("api.startup.db_connected")
    else:
        log.warning("api.startup.db_unavailable", hint="Run docker-compose up -d to start PostgreSQL")
    yield
    log.info("api.shutdown")


app = FastAPI(
    title="AI Job Application Co-pilot API",
    description=(
        "Multi-agent orchestration system for resume tailoring, gap analysis, "
        "interview prep, cold email, and learning roadmap generation."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ─────────────────────────────────────────────────────────────────────
STREAMLIT_ORIGIN = os.getenv("STREAMLIT_ORIGIN", "http://localhost:8501")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[STREAMLIT_ORIGIN, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routes ────────────────────────────────────────────────────────────────────
app.include_router(applications_router)
app.include_router(analytics_router)


@app.get("/health", tags=["Health"])
async def health():
    db_ok = await check_connection()
    return {"status": "ok", "database": "connected" if db_ok else "unavailable"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("FASTAPI_PORT", "8000"))
    uvicorn.run("api.main:app", host="0.0.0.0", port=port, reload=True)
