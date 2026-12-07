"""The retrieval pipeline with fake search + fake reranker (no models needed)."""
import app.retrieval.pipeline as pipeline


class Point:
    def __init__(self, name, score):
        self.payload = {"headings": [], "text": name}
        self.score = score


def fake_search(client, vector, top_k, scope=None):
    # embedding order: the Egyptian article first (the real bug we saw)
    return [Point("egypt article 90", 0.615), Point("uae article 9", 0.604), Point("wages", 0.55)][:top_k]


def fake_rerank(question, texts):
    return [{"egypt article 90": 0.18, "uae article 9": 0.41, "wages": 0.0}[t.strip()] for t in texts]


def setup(monkeypatch):
    monkeypatch.setattr(pipeline, "get_client", lambda: None)
    monkeypatch.setattr(pipeline, "search", fake_search)
    monkeypatch.setattr(pipeline, "rerank_scores", fake_rerank)


def test_reranker_fixes_the_order(monkeypatch):
    setup(monkeypatch)
    hits = pipeline.retrieve("federal probation?", [0.0], top_k=2, use_reranker=True, candidates=3)
    assert [h.payload["text"] for h in hits] == ["uae article 9", "egypt article 90"]
    assert hits[0].dense_score == 0.604          # original score is kept for analysis


def test_without_reranker_keeps_embedding_order(monkeypatch):
    setup(monkeypatch)
    hits = pipeline.retrieve("federal probation?", [0.0], top_k=2, use_reranker=False)
    assert [h.payload["text"] for h in hits] == ["egypt article 90", "uae article 9"]
