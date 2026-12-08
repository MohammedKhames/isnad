"""Step 18 — End-to-end answer evaluation on the gold set (RAGAS-style, quota friendly).

For every gold question:  Isnad answers it (1 LLM call) -> a judge grades it (1 LLM call)
Results are cached per question, so an interrupted run CONTINUES where it stopped.

Run:
  uv run python scripts/eval_answers.py --name full_pipeline --limit 10   # quick try
  uv run python scripts/eval_answers.py --name full_pipeline              # everything (resumes)
  uv run python scripts/eval_answers.py --name full_pipeline --report     # summary only
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings  # noqa: E402
from app.evaluation.judge import CORRECTNESS_SCORE, faithfulness, judge  # noqa: E402
from app.generation.answerer import answer_question  # noqa: E402
from app.generation.prompt import UNSPECIFIED_MARKERS, is_not_available  # noqa: E402

GOLD = Path("eval/gold_qa.jsonl")
RESULTS = Path("eval/results")


def is_refusal(text: str, strict: bool = True) -> bool:
    """strict = the exact rule-4 sentence; lenient = the same meaning in other words."""
    return is_not_available(text, strict=strict)


def admits_unspecified(text: str) -> bool:
    """Rule 9: related facts given, but the answer says the asked detail is not in the documents."""
    return any(m.lower() in text.lower() for m in UNSPECIFIED_MARKERS)


def citation_hits(answer, item: dict) -> tuple[int, int]:
    """(citations pointing to the gold file+pages, all citations)."""
    good = sum(1 for c in answer.citations
               if c.source_file == item["source_file"]
               and set(range(c.page_start, c.page_end + 1)) & set(item["pages"]))
    return good, len(answer.citations)


def answer_with_retry(question: str, waits: int = 5):
    for attempt in range(waits + 1):
        try:
            return answer_question(question)
        except RuntimeError:
            if attempt == waits:
                raise
            print("   [answer] all models rate-limited, waiting 60 s...")
            time.sleep(60)


def evaluate_one(item: dict, judge_models: list[str]) -> dict:
    start = time.perf_counter()
    ans = answer_with_retry(item["question"])
    row = {"id": item["id"], "question_lang": item["question_lang"], "cross_lingual": item["cross_lingual"],
           "answerable": item["answerable"], "source_file": item["source_file"], "answer": ans.text,
           "model": ans.model, "latency_s": round(time.perf_counter() - start, 2),
           "refused": is_refusal(ans.text), "refused_lenient": is_refusal(ans.text, strict=False),
           "admits_unspecified": admits_unspecified(ans.text),
           "n_citations": len(ans.citations)}

    if not item["answerable"]:
        # correct = a clean refusal, OR (rule 9) related facts + "the documents do not specify ..."
        row["refusal_correct"] = (row["refused"] and not ans.citations) or row["admits_unspecified"]
        # lenient: a refusal in other words also counts (reported separately, never mixed with strict)
        row["refusal_correct_lenient"] = (row["refused_lenient"] and not ans.citations) or row["admits_unspecified"]
        return row

    good, total = citation_hits(ans, item)
    row["citation_precision"] = good / total if total else None
    row["citation_hit"] = good > 0
    if row["refused"]:                       # a wrong refusal: nothing to judge
        row.update(faithfulness=None, correctness="incorrect", correctness_score=0.0, judge_reason="refused")
        return row

    verdict, judge_model = judge(item["question"], item["expected_answer"], ans.retrieved, ans.text, judge_models)
    row.update(faithfulness=faithfulness(verdict), correctness=verdict.correctness,
               correctness_score=CORRECTNESS_SCORE.get(verdict.correctness, 0.0),
               unsupported_claims=[c.claim for c in verdict.claims if not c.supported],
               judge_model=judge_model, judge_reason=verdict.reason)
    return row


def mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def fmt(v) -> str:
    return "  -  " if v is None else f"{v:6.1%}"


def lenient_ok(r: dict) -> bool:
    # recomputed from the saved answer, so older result files get the lenient score too
    return (is_refusal(r["answer"], strict=False) and r["n_citations"] == 0) or r.get("admits_unspecified", False)


def report(rows: list[dict], name: str) -> None:
    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    groups = {"ALL answerable": ans,
              "question in Arabic": [r for r in ans if r["question_lang"] == "ar"],
              "question in English": [r for r in ans if r["question_lang"] == "en"],
              "cross-lingual": [r for r in ans if r["cross_lingual"]]}
    print(f"\n=== Answer evaluation: {name}  ({len(ans)} answerable + {len(unans)} not-in-docs) ===\n")
    print(f"  {'group':<22} {'n':>4} {'Faithful':>9} {'Correct':>9} {'Cite hit':>9} {'Cite prec':>10} {'False refusal':>14}")
    for g, rs in groups.items():
        if rs:
            print(f"  {g:<22} {len(rs):>4} {fmt(mean(r['faithfulness'] for r in rs)):>9} "
                  f"{fmt(mean(r['correctness_score'] for r in rs)):>9} "
                  f"{fmt(mean(float(r['citation_hit']) for r in rs)):>9} "
                  f"{fmt(mean(r['citation_precision'] for r in rs)):>10} "
                  f"{fmt(mean(float(r['refused']) for r in rs)):>14}")
    if unans:
        print(f"\n  Not-in-docs questions correctly refused: {sum(r['refusal_correct'] for r in unans)}/{len(unans)} strict"
              f", {sum(lenient_ok(r) for r in unans)}/{len(unans)} lenient"
              f"  (of which 'documents do not specify': {sum(r.get('admits_unspecified', False) for r in unans)})")
        wrong = [r["id"] for r in unans if not r["refusal_correct"]]
        if wrong:
            print(f"  Should have refused: {', '.join(wrong)}")
    lat = [r["latency_s"] for r in rows]
    print(f"  Latency per question: median {statistics.median(lat):.1f} s, max {max(lat):.1f} s")
    bad = [r for r in ans if (r["faithfulness"] or 1) < 1 or r["correctness"] != "correct"]
    if bad:
        print("\n  Questions to inspect (not fully faithful or not fully correct):")
        for r in bad:
            print(f"   {r['id']}: faithful={fmt(r['faithfulness'])} {r['correctness']:<9} {r.get('judge_reason', '')[:90]}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="full_pipeline")
    p.add_argument("--limit", type=int, help="evaluate a random sample of N questions (same N -> same sample)")
    p.add_argument("--sleep", type=float, default=4.0, help="seconds between questions (free-tier rate limit)")
    p.add_argument("--judge-models", nargs="+",
                   help="judge models (default: the fallback models first, so the judge differs from the answerer)")
    p.add_argument("--report", action="store_true", help="only print the summary of cached results")
    args = p.parse_args()

    items = [json.loads(line) for line in GOLD.read_text(encoding="utf-8").splitlines()]
    if args.limit:
        items = random.Random(42).sample(items, min(args.limit, len(items)))
    chain = get_settings().gemini_models          # [main, fallback1, fallback2, ...]
    judge_models = args.judge_models or chain[1:] + chain[:1]

    RESULTS.mkdir(parents=True, exist_ok=True)
    cache_path = RESULTS / f"answers_{args.name}.jsonl"
    done = {}
    if cache_path.exists():
        done = {r["id"]: r for r in map(json.loads, cache_path.read_text(encoding="utf-8").splitlines())}

    if not args.report:
        todo = [i for i in items if i["id"] not in done]
        print(f"{len(items)} questions, {len(items) - len(todo)} already cached, {len(todo)} to run. "
              f"Judge models: {judge_models}")
        with cache_path.open("a", encoding="utf-8") as cache:
            for n, item in enumerate(todo, start=1):
                row = evaluate_one(item, judge_models)
                done[item["id"]] = row
                cache.write(json.dumps(row, ensure_ascii=False) + "\n")
                cache.flush()                              # saved immediately: safe to stop any time
                if item["answerable"]:
                    status = f"{row['correctness']:<9} faithful={fmt(row['faithfulness'])}"
                else:
                    status = "refused correctly" if row["refusal_correct"] else "SHOULD HAVE REFUSED"
                print(f"[{n:>3}/{len(todo)}] {item['id']}  {status}  {row['latency_s']}s  ({row['model']})")
                time.sleep(args.sleep)

    report([done[i["id"]] for i in items if i["id"] in done], args.name)


if __name__ == "__main__":
    main()
