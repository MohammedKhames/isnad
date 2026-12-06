"""Isnad API entry point.

Run with:  uv run uvicorn app.main:app --reload
Docs at:   http://localhost:8000/docs
"""
from fastapi import FastAPI

from app.api.health import router as health_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Trusted, source-grounded bilingual (Arabic-English) knowledge assistant",
    version="0.1.0",
)

app.include_router(health_router)


@app.get("/")
def root() -> dict:
    return {"app": settings.app_name, "environment": settings.environment, "docs": "/docs"}
