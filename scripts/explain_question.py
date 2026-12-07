"""Debug one gold question: compare the embedding ranking with the reranker ranking.

Run:  uv run python scripts/explain_question.py g032
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.arabic import normalize_arabic  # noqa: E402
from app.retrieval.embedder import embed  # noqa: E402
from app.retrieval.pipeline import retrieve  # noqa: E402

GOLD = Path("eval/gold_qa.jsonl")
SHOW = 10


def is_correct(payload: dict, item: dict) -> bool:
    pages = set(range(payload["page_start"], payload["page_end"] + 1))
    return payload["source_file"] == item["source_file"] and bool(pages & set(item["pages"]))


def show(title: str, hits: list, item: dict) -> None:
    print(f"\n--- {title} ---")
    for rank, h in enumerate(hits, start=1):
        p = h.payload
        exact = item.get("chunk_id") and p["chunk_id"] == item["chunk_id"]
        mark = "✅" if exact else ("📄" if item["answerable"] and is_correct(p, item) else "  ")
        heading = (" > ".join(p["headings"]) or "-")[:40]
        print(f"{mark} #{rank:<2} score {h.score:.3f}  {p['source_file']} p.{p['page_start']:<3} {heading}")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/explain_question.py <question_id>")
    items = {json.loads(line)["id"]: json.loads(line) for line in GOLD.read_text(encoding="utf-8").splitlines()}
    item = items[sys.argv[1]]
    question = normalize_arabic(item["question"])
    vector = embed([question])[0]

    print(f"Q [{item['id']}]: {item['question']}")
    print(f"Expected: {item['expected_answer']}")
    print(f"Gold source: {item['source_file']} pages {item['pages']}")
    print("Legend: ✅ exact gold chunk   📄 same page, different chunk")

    dense = retrieve(question, vector, top_k=SHOW, use_reranker=False)
    reranked = retrieve(question, vector, top_k=SHOW, use_reranker=True, candidates=30)
    show("Embedding only", dense, item)
    show("Embedding + reranker", reranked, item)

    gold = next((h for h in reranked if item["answerable"] and is_correct(h.payload, item)), None) \
        or next((h for h in dense if item["answerable"] and is_correct(h.payload, item)), None)
    if gold:
        print("\n--- Text of the gold chunk (what the reranker had to read) ---")
        print(gold.payload["text"][:700])


if __name__ == "__main__":
    main()
