"""Step 10 — Measure retrieval quality on the gold set (no LLM, so it is fast and free).

For every answerable question we search the top 10 chunks and check two things:
  * page match  (lenient): a chunk from the right file covering one of the right pages
  * chunk match (strict) : the exact chunk the question was written from
A page can hold several chunks, so page match can count a wrong chunk as correct
(found on question g032). Questions written by hand have no chunk_id and are
scored by page only.

Metrics
  Hit@k  : share of questions whose answer appears in the top k results
  MRR    : mean of 1/rank of the first correct chunk (1.0 = always ranked first)

For "not in documents" questions there is no right chunk; we report their top-1
score next to the answerable ones — the gap tells us if a score threshold
could later detect unanswerable questions.

Run:
  uv run python scripts/eval_retrieval.py --name baseline_dense --no-rerank
  uv run python scripts/eval_retrieval.py --name dense_rerank30
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.arabic import normalize_arabic  # noqa: E402
from app.retrieval.embedder import embed  # noqa: E402
from app.retrieval.pipeline import retrieve  # noqa: E402

GOLD = Path("eval/gold_qa.jsonl")
RESULTS_DIR = Path("eval/results")
TOP_K = 10


def is_correct(payload: dict, item: dict) -> bool:
    pages = set(range(payload["page_start"], payload["page_end"] + 1))
    return payload["source_file"] == item["source_file"] and bool(pages & set(item["pages"]))


def first_correct_rank(hits: list, item: dict, strict: bool = False) -> int | None:
    for rank, hit in enumerate(hits, start=1):
        if strict and item.get("chunk_id"):
            if hit.payload["chunk_id"] == item["chunk_id"]:
                return rank
        elif is_correct(hit.payload, item):
            return rank
    return None


def summarize(rows: list[dict], key: str = "rank") -> dict:
    n = len(rows)
    if n == 0:
        return {"n": 0}
    ranks = [r[key] for r in rows]
    return {
        "n": n,
        "hit@1": sum(r is not None and r <= 1 for r in ranks) / n,
        "hit@5": sum(r is not None and r <= 5 for r in ranks) / n,
        "hit@10": sum(r is not None for r in ranks) / n,
        "mrr": sum(1 / r for r in ranks if r) / n,
    }


def print_table(title: str, groups: dict[str, dict]) -> None:
    print(f"\n{title}")
    print(f"  {"group":<30} {'n':>4} {'Hit@1':>7} {'Hit@5':>7} {'Hit@10':>7} {'MRR':>6}")
    for name, m in groups.items():
        if m["n"]:
            print(f"  {name:<30} {m['n']:>4} {m['hit@1']:>7.1%} {m['hit@5']:>7.1%} "
                  f"{m['hit@10']:>7.1%} {m['mrr']:>6.3f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="run", help="label for this experiment, e.g. baseline_dense")
    parser.add_argument("--no-rerank", action="store_true", help="dense retrieval only")
    parser.add_argument("--candidates", type=int, default=30, help="candidates given to the reranker")
    args = parser.parse_args()
    use_reranker = not args.no_rerank

    items = [json.loads(line) for line in GOLD.read_text(encoding="utf-8").splitlines()]
    questions = [normalize_arabic(i["question"]) for i in items]
    vectors = embed(questions)             # one batch for all questions: much faster

    rows = []
    for item, question, vector in zip(items, questions, vectors, strict=True):
        hits = retrieve(question, vector, top_k=TOP_K, use_reranker=use_reranker,
                        candidates=max(args.candidates, TOP_K))
        rows.append({
            "id": item["id"],
            "answerable": item["answerable"],
            "question_lang": item["question_lang"],
            "cross_lingual": item["cross_lingual"],
            "source_file": item["source_file"],
            "rank": first_correct_rank(hits, item) if item["answerable"] else None,
            "rank_strict": first_correct_rank(hits, item, strict=True) if item["answerable"] else None,
            "top1_score": hits[0].score if hits else 0.0,
            "top1_source": f"{hits[0].payload['source_file']} p.{hits[0].payload['page_start']}" if hits else "",
        })

    answerable = [r for r in rows if r["answerable"]]
    groups = {
        "ALL answerable": summarize(answerable),
        "question in Arabic": summarize([r for r in answerable if r["question_lang"] == "ar"]),
        "question in English": summarize([r for r in answerable if r["question_lang"] == "en"]),
        "same language": summarize([r for r in answerable if not r["cross_lingual"]]),
        "cross-lingual": summarize([r for r in answerable if r["cross_lingual"]]),
    }
    by_file = {f: summarize([r for r in answerable if r["source_file"] == f])
               for f in sorted({r["source_file"] for r in answerable})}
    strict = {"ALL answerable (chunk match)": summarize(answerable, key="rank_strict"),
              "cross-lingual (chunk match)": summarize([r for r in answerable if r["cross_lingual"]],
                                                       key="rank_strict")}

    setup = f"dense + reranker (top {args.candidates})" if use_reranker else "dense only"
    print(f"\n=== Retrieval evaluation: {args.name}  [{setup}]  ({len(rows)} questions) ===")
    print_table("Overall and by language (page match)", groups)
    print_table("Strict: exact chunk match", strict)
    print_table("By source file (page match)", by_file)

    unanswerable = [r["top1_score"] for r in rows if not r["answerable"]]
    if unanswerable:
        print("\nTop-1 similarity score (can a threshold spot 'not in documents' questions?)")
        print(f"  answerable     median {statistics.median(r['top1_score'] for r in answerable):.3f}  "
              f"min {min(r['top1_score'] for r in answerable):.3f}")
        print(f"  not in docs    median {statistics.median(unanswerable):.3f}  max {max(unanswerable):.3f}")

    misses = [r for r in answerable if r["rank"] is None or r["rank"] > 5]
    print(f"\nMissed in top 5: {len(misses)} question(s) -> ids: {', '.join(r['id'] for r in misses) or '-'}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"retrieval_{args.name}_{datetime.now():%Y%m%d_%H%M}.json"
    out.write_text(json.dumps({"name": args.name, "top_k": TOP_K, "reranker": use_reranker,
                               "candidates": args.candidates if use_reranker else None, "summary": groups, "strict": strict, "by_file": by_file,
                               "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved -> {out}")


if __name__ == "__main__":
    main()
