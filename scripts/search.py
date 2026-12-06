"""Step 6b — Ask a question and see which chunks come back (no LLM yet).

Run:
  uv run python scripts/search.py "كم مدة الإجازة السنوية للعامل؟"
  uv run python scripts/search.py "How many days of annual leave does a worker get?"
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.arabic import normalize_arabic  # noqa: E402
from app.retrieval.embedder import embed  # noqa: E402
from app.retrieval.vector_store import get_client, search  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit('Usage: python scripts/search.py "your question"')
    question = normalize_arabic(" ".join(sys.argv[1:]))   # same cleaning as the documents!
    query_vector = embed([question])[0]

    print(f"\nQ: {question}\n")
    for rank, hit in enumerate(search(get_client(), query_vector, top_k=5), start=1):
        p = hit.payload
        pages = f"p.{p['page_start']}" if p["page_start"] == p["page_end"] else f"p.{p['page_start']}-{p['page_end']}"
        heading = " > ".join(p["headings"]) or "-"
        print(f"#{rank}  score {hit.score:.3f}  |  {p['source_file']}  {pages}  |  {heading}")
        print(f"    {p['text'][:220]}{'...' if len(p['text']) > 220 else ''}\n")


if __name__ == "__main__":
    main()
