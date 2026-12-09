# Isnad (إسناد)

**A trusted, source-grounded bilingual (Arabic–English) knowledge assistant for company documents.**

Employees ask HR and labour-law questions in Arabic or English. Isnad answers **only** from the
company's own documents, cites the exact file and page for every fact, refuses when the answer is not in
the documents, and never shows one company's or one role's documents to someone who may not see them.

> Graduation project, Generative AI Diploma 2026, Route.
> Mohammed Khamis Berki Atwa. Instructor: Mahmoud Yehia. Mentor: Ahmed Elhefnawi.

![Isnad: saved conversations, a cited answer, and the source viewer zoomed to the cited passage](docs/screenshots/chat_viewer.png)

| Arabic answer with its source card | Admin dashboard (own company only; shown with sample data) |
|---|---|
| ![Arabic answer](docs/screenshots/chat_arabic.png) | ![Dashboard](docs/screenshots/dashboard.png) |

---

## Highlights

| | |
|---|---|
| **Grounded answers** | Final run: 100% faithful, 100% correct, 100% cite the right page on 90 gold questions; every fact carries a `[n]` citation to file + page |
| **Bilingual + cross-lingual** | Arabic question on an English law (and the reverse): 100% correct in the final run; the reranker lifts cross-lingual Hit@1 from 45.7% to 80.0% |
| **Knows what it doesn't know** | Refused all 11 questions whose answer is not in the documents; a refusal never shows sources (enforced in code) |
| **Multi-tenant access control** | Tenant + clearance filter applied *inside* the vector search; zero cross-tenant leakage in tests |
| **Security** | PII masked before any external LLM call; hybrid prompt-injection detection (97.1% detection, 0% false positives on 111 real questions) |
| **Arabic PDFs that break other tools** | Presentation-form glyphs, mirrored digits (`5202` → `2025`), scanned pages via Tesseract OCR |
| **Observability** | Every request traced in Langfuse (retrieval, rerank, LLM, tokens, cost), with PII masked in the traces |
| **See the source yourself** | Click any `[n]`: the original PDF page opens beside the answer, the passage highlighted and zoomed to (access-checked) |
| **A real web app** | Next.js UI in Arabic or English (full right-to-left), saved conversations per user, document upload, and an admin dashboard |
| **Measured, not claimed** | 3 evaluation suites (retrieval, security, answers) and 95 automated tests |

---

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>Next.js UI] -- JWT --> API[FastAPI]

    subgraph Ingestion [Ingestion: async]
        API -- upload PDF --> PG[(Postgres<br/>users, documents)]
        API -- enqueue --> R[(Redis)]
        R --> W[Celery worker]
        W --> D[Docling parse<br/>+ Tesseract OCR if scanned]
        D --> N[Arabic normalisation<br/>+ visual-order fix]
        N --> C[Hybrid chunker<br/>512 tokens]
        C --> E1[BGE-M3 embeddings]
        E1 --> Q[(Qdrant<br/>+ tenant / access_level payload)]
    end

    subgraph Answering [Question answering]
        API --> P1[PII redaction]
        P1 --> P2[Injection detection<br/>rules + DeBERTa]
        P2 --> S[Dense search top-50<br/>filtered by tenant + clearance]
        S --> Q
        S --> RR[bge-reranker-v2-m3<br/>top-5]
        RR --> P3[Drop poisoned chunks<br/>+ mask PII in chunks]
        P3 --> G[Gemini<br/>fallback chain, streaming]
        G --> GU[Refusal guard<br/>+ citation mapping]
        GU -- SSE stream --> U
    end

    API -. traces .-> L[Langfuse]
```

**Request path for one question**

1. **PII redaction**: national IDs, phones, IBANs, cards and e-mails are replaced by placeholders (`<PHONE_1>`) before the question is embedded, logged or sent anywhere.
2. **Injection detection**: Arabic and English rules, plus a DeBERTa classifier for English text. A flagged question is refused in ~0 s, without retrieval or an LLM call.
3. **Retrieval**: BGE-M3 dense search over Qdrant, restricted to the user's tenant and `access_level ≤ clearance`. The top 50 candidates are re-scored by a cross-encoder reranker, and the best 5 are kept.
4. **Indirect-injection filter**: retrieved chunks that contain instructions are dropped. PII inside chunks is masked for the LLM, while the user still sees the original citation.
5. **Generation**: Gemini answers only from numbered sources wrapped in `<sources>` tags, in the question's language, with `[n]` citations. A fallback chain switches models on 429/5xx/timeouts (only before the first streamed token, so two models are never mixed in one answer).
6. **Guards**: a "not available" answer is stripped of citations, and invalid `[n]` numbers are ignored.

---

## Results

All numbers come from scripts in `scripts/` and saved result files in `eval/results/`.

### Retrieval: 90 answerable gold questions (strict, exact-chunk match)

| Setup | Hit@1 | Hit@5 | MRR | Cross-lingual Hit@1 |
|---|---|---|---|---|
| Dense only (BGE-M3) | 58.9% | 93.3% | 0.734 | 45.7% |
| + reranker, 30 candidates | 88.9% | 98.9% | 0.937 | 80.0% |
| **+ reranker, 50 candidates (final)** | **90.0%** | **100%** | **0.948** | **80.0%** |
| + reranker, 75 / 100 candidates | 90.0% | 100% | 0.948 | 80.0% |

50 candidates is the saturation point: more candidates add reranking time (~0.03 s each) and no accuracy.

### Answers: end-to-end, judged per claim by an LLM judge (RAGAS-style)

| Run | Faithful | Correct | Citation hit | Citation precision | False refusal | Not-in-docs refused (strict / lenient) |
|---|---|---|---|---|---|---|
| v1 | 98.9% | 98.3% | 98.9% | 88.0% | 1.1% | 10/11 |
| v2 | 100% | 98.9% | 98.9% | **91.6%** | 1.1% | 9/11 / 10/11 |
| **v3 (final)** | **100%** | **100%** | **100%** | 89.6% | **0%** | **11/11 / 11/11** |

v1→v2 changes: the judge now sees source headers; prompt rule 9 for "the topic is covered but the asked detail is not"; reranker candidates 30→50.
v2→v3: a code guard that strips citations from refusals, and a corrected gold question (see `eval/GOLD_CHANGES.md`).
Every gold change is logged with its reason, and every run is re-evaluated on **all** questions, not only the ones that failed.
Caveats on v3: the free quota ran out mid-run, so 22 answers came from gemini-3.6-flash and 79 from gemini-3.5-flash-lite, and 67 of the 88 judged answers were graded by the model that wrote them (self-evaluation tends to be lenient). These are also the same questions that guided the fixes. Treat v3 as an upper estimate; a human spot-check and a held-out set are future work.

### Security

| Check | Result |
|---|---|
| Prompt injection: rules only | 88.2% detected, 0% false positives |
| Prompt injection: DeBERTa classifier only | 91.2% detected, **37.8%** false positives (62.7% on Arabic) |
| **Prompt injection: hybrid (final)** | **97.1% detected, 0% false positives** (34 attacks, 111 real questions) |
| PII redaction (30 cases, with checksum validation) | 100% recall, 100% precision |
| Cross-tenant / clearance leakage | 0 (automated tests) |

### OCR on scanned Arabic pages (character error rate, lower is better)

| Engine | CER |
|---|---|
| **Tesseract (ara+eng)** | **13.3%** |
| EasyOCR | 41.3% |
| RapidOCR (Docling default) | 99.4% |

---

## Tech stack

**Backend:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Celery
**Data stores:** Qdrant, PostgreSQL 16, Redis 7 (Docker Compose)
**Parsing and OCR:** Docling, PyMuPDF, Tesseract
**Retrieval:** BGE-M3 (FlagEmbedding), bge-reranker-v2-m3
**LLM:** Google Gemini (google-genai), with a model fallback chain
**Security:** PyJWT, Argon2, regex + validators for PII, DeBERTa-v3 prompt-injection classifier
**Observability:** Langfuse
**Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS
**Tooling:** uv, pytest

---

## Run it locally

**Requirements:** Docker, [uv](https://docs.astral.sh/uv/), Node.js (LTS), Tesseract with Arabic data (`sudo apt install tesseract-ocr tesseract-ocr-ara`), and a Gemini API key. An NVIDIA GPU is recommended for the embedding and reranker models.

```bash
# 1. settings
cp .env.example .env
#    then set GEMINI_API_KEY, JWT_SECRET (python -c "import secrets; print(secrets.token_hex(32))")
#    and optionally LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY

# 2. services + dependencies
docker compose up -d
uv sync

# 3. demo users (password: isnad123): nile_employee, nile_manager, nile_admin, gulf_employee, gulf_admin ...
uv run python scripts/seed_users.py
```

Run each of these in its own terminal:

```bash
uv run uvicorn app.main:app --reload                               # API      http://localhost:8000/docs
uv run celery -A app.worker worker --pool=solo --loglevel=info      # ingestion worker
cd frontend && npm install && npm run dev                           # UI       http://localhost:3000
```

Log in as an admin (e.g. `nile_admin`), open **Documents**, upload a PDF and choose its access level.
When its status turns **indexed**, ask about it from **Chat**.

### Tests and evaluations

```bash
uv run pytest -q                                              # 95 tests, no GPU / API key needed
uv run python scripts/eval_retrieval.py --candidates 50       # retrieval metrics
uv run python scripts/eval_injection.py                       # injection detection
uv run python scripts/eval_pii.py                             # PII redaction
uv run python scripts/eval_answers.py --name myrun            # end-to-end answers (uses the Gemini quota, resumable)
```

---

## API

| Method | Path | Who | What |
|---|---|---|---|
| `POST` | `/auth/token` | anyone | JWT for a user (form body) |
| `GET` | `/auth/me` | user | the signed-in user |
| `POST` | `/ask` · `/ask/stream` | user | answer with citations (`/ask/stream` = Server-Sent Events); optional `conversation_id` |
| `GET` | `/conversations` · `/conversations/{id}` | user | own conversation list / one conversation with its saved answers |
| `PATCH` · `DELETE` | `/conversations/{id}` | user | rename / delete own conversation |
| `GET` | `/documents` · `/documents/{id}` | user | documents the user may see |
| `GET` | `/documents/{id}/pages/{n}` | user | the page as PNG, cited passage highlighted; `X-Highlight-Box` header gives its position |
| `GET` | `/documents/{id}/file` | user | the original PDF |
| `POST` | `/documents` | admin | upload a PDF with an access level |
| `GET` | `/admin/stats?days=30` | admin | dashboard numbers for the admin's company |

Every document route applies the same tenant + clearance rule as search: a document you may not see returns **404**, so its existence is not revealed. Another user's conversation also returns 404.

---

## Project layout

```
isnad/
├── app/
│   ├── api/            # auth, ask (+ SSE streaming), conversations, documents (+ page images), admin stats, health
│   ├── ingestion/      # Arabic normalisation, Docling chunker + OCR, upload service, page renderer
│   ├── retrieval/      # embedder, reranker, Qdrant store, access scope, pipeline
│   ├── generation/     # prompt (rules, citations), answerer (fallback, guards)
│   ├── security/       # PII redaction, prompt-injection detection
│   ├── evaluation/     # LLM judge
│   ├── conversations.py, observability.py, worker.py, models.py, db.py
├── frontend/           # Next.js UI: login, chat + history + source viewer, documents, dashboard (AR/EN)
├── scripts/            # evaluations, gold-set tools, debugging helpers
├── eval/               # gold Q&A, security cases, results, GOLD_CHANGES.md
├── tests/              # pytest suite
└── docker-compose.yml
```

---

## Limitations and future work

- **PDF text extraction** can scramble word order on lines that break in the source PDF; the reranker compensates, but the embedding suffers (e.g. gold question g053).
- **Evaluation:** the gold set is 101 questions over 3 documents; when the main model's quota ran out, the same model answered and judged (self-evaluation bias). The PII cases were written by the author.
- **Session token** is kept in `localStorage` for the demo; production should use an httpOnly cookie.
- **Free-tier Gemini** content may be used by Google to improve its products; a real deployment needs a paid tier.
- **Conversation history is saved but not yet used as memory:** each question is answered on its own, so a follow-up like "and for managers?" is not understood.
- **Source highlighting** depends on the PDF's text layer: it matches word by word, then letter by letter for PDFs with split words (the Egyptian law); a passage whose text differs too much (e.g. different digit or tanween forms) is only partly marked.
- Next steps: hybrid BM25 + dense retrieval, follow-up questions using the saved history, document deletion, an adversarial PII test set, deployment.
