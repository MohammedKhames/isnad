"""Isnad API entry point.

Run with:  uv run uvicorn app.main:app --reload
Docs at:   http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.ask import router as ask_router
from app.api.health import router as health_router
from app.core.config import get_settings

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once when the server starts (before the first request) and once at shutdown.

    We load the 2 GB embedding model here, so the FIRST user does not wait for it.
    """
    if settings.warmup_models:
        from app.retrieval.embedder import embed
        embed(["warmup"])
        print("Embedding model loaded and ready.")
        if settings.use_reranker:
            from app.retrieval.reranker import rerank_scores
            rerank_scores("warmup", ["warmup"])
            print("Reranker loaded and ready.")
    yield


app = FastAPI(
    title=settings.app_name,
    description="Trusted, source-grounded bilingual (Arabic-English) knowledge assistant",
    version="0.3.0",
    lifespan=lifespan,
)

app.include_router(health_router)
app.include_router(ask_router)


@app.get("/")
def root() -> dict:
    return {"app": settings.app_name, "environment": settings.environment, "docs": "/docs"}
