"""FastAPI application entrypoint for MemGit."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes_agent import router as agent_router
from backend.api.routes_memory import router as memory_router
from backend.api.routes_sec import get_data_dir, seed_baseline_if_empty
from backend.api.routes_sec import router as sec_router
from backend.api.schemas import HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Auto-seed clean Acme Corp baseline on startup when workspace is empty."""
    if os.environ.get("MEMGIT_TEST_MODE") != "1" and os.environ.get("MEMGIT_AUTO_SEED", "1") != "0":
        seed_baseline_if_empty(get_data_dir())
    yield


app = FastAPI(
    title="MemGit — Agent Memory Version Control",
    version="0.1.0",
    description=(
        "Cryptographic provenance, blame tracing, and surgical rollback for AI agent memory."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(memory_router)
app.include_router(agent_router)
app.include_router(sec_router)


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
def health_check() -> HealthResponse:
    """Return service health status."""
    return HealthResponse(status="ok")
