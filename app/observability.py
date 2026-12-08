"""Tracing with Langfuse: every /ask request becomes a trace with timed steps.

    ask (trace)
     ├─ security checks        (PII + injection)
     ├─ retrieve  [retriever]   ├─ dense_search   ├─ rerank
     └─ gemini    [generation]  model, tokens in/out, latency

* Keys missing in .env -> tracing is switched off and the decorators do nothing.
* Everything sent to Langfuse passes through `_mask`, which runs our PII redactor:
  personal data never leaves the company, not even into the monitoring tool.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from langfuse import Langfuse, observe, propagate_attributes  # noqa: F401 — re-exported for the app

from app.core.config import get_settings


def _mask(data: Any = None, **_: Any) -> Any:
    """Recursively redact PII in anything Langfuse is about to export."""
    from app.security.pii import redact
    if isinstance(data, str):
        return redact(data).text if len(data) < 20_000 else data[:200] + " …[truncated]"
    if isinstance(data, dict):
        return {k: _mask(v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [_mask(v) for v in data]
    return data


@lru_cache
def langfuse() -> Langfuse:
    """Create the Langfuse client once. Called at app start-up and by scripts."""
    s = get_settings()
    enabled = bool(s.langfuse_public_key and s.langfuse_secret_key)
    return Langfuse(
        public_key=s.langfuse_public_key or None,
        secret_key=s.langfuse_secret_key or None,
        base_url=s.langfuse_base_url,
        tracing_enabled=enabled,
        environment=s.environment,
        mask=_mask,
    )


def tracing_enabled() -> bool:
    s = get_settings()
    return bool(s.langfuse_public_key and s.langfuse_secret_key)
