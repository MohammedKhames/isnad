# Isnad (إسناد)

Trusted, source-grounded bilingual (Arabic–English) knowledge assistant for the enterprise.
Graduation project — Generative AI Diploma 2026 (Route).

## Quick start

```bash
cp .env.example .env          # local settings
docker compose up -d          # start Qdrant, Postgres, Redis
uv sync                       # create .venv and install dependencies
uv run uvicorn app.main:app --reload
```

- API docs: http://localhost:8000/docs
- Health:   http://localhost:8000/health
- Qdrant dashboard: http://localhost:6333/dashboard

Run tests: `uv run pytest -v`

## Project layout

```
isnad/
├── app/
│   ├── main.py          # FastAPI app (entry point)
│   ├── core/config.py   # typed settings from .env
│   └── api/health.py    # /health — checks all services
├── tests/               # pytest tests
├── docker-compose.yml   # Qdrant + Postgres + Redis
├── pyproject.toml       # dependencies (managed by uv)
└── .env.example         # template for .env (never commit .env)
```

## Progress

- [x] Step 1 — Project skeleton, infrastructure, health check
- [ ] Step 2 — Collect the corpus + first PDF parsing
- [ ] Step 3 — Chunking + embeddings into Qdrant
- [ ] Step 4 — Retrieval + LLM answers with page citations
- [ ] Step 5 — Gold Q&A test set (60 questions)
