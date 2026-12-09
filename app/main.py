"""Isnad API entry point.

Run with:  uv run uvicorn app.main:app --reload
Docs at:   http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.ask import router as ask_router
from app.api.auth import router as auth_router
from app.api.conversations import router as conversations_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.core.config import get_settings

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once when the server starts (before the first request) and once at shutdown.

    We load the 2 GB embedding model here, so the FIRST user does not wait for it.
    """
    from app.db import init_db
    from app.observability import langfuse, tracing_enabled
    init_db()   # create tables if they do not exist yet
    langfuse()  # start the tracing client (does nothing if keys are not set)
    print(f"Langfuse tracing: {'ON' if tracing_enabled() else 'OFF (no keys in .env)'}")
    if settings.warmup_models:
        from app.retrieval.embedder import embed
        embed(["warmup"])
        print("Embedding model loaded and ready.")
        if settings.use_reranker:
            from app.retrieval.reranker import rerank_scores
            rerank_scores("warmup", ["warmup"])
            print("Reranker loaded and ready.")
        if settings.injection_mode in ("classifier", "hybrid"):
            from app.security.injection import classifier_says_injection
            classifier_says_injection("warmup")
            print("Injection classifier loaded and ready.")
    yield
    langfuse().flush()   # send the last traces before the server stops


app = FastAPI(
    title=settings.app_name,
    description="Trusted, source-grounded bilingual (Arabic-English) knowledge assistant",
    version="0.7.0",
    lifespan=lifespan,
)

# the browser blocks calls from http://localhost:3000 (UI) to :8000 (API) unless the API allows that origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Highlight-Box"],   # otherwise the browser hides this header from our JS
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(ask_router)
app.include_router(documents_router)
app.include_router(conversations_router)
app.include_router(admin_router)


@app.get("/")
def root() -> dict:
    return {"app": settings.app_name, "environment": settings.environment, "docs": "/docs"}
