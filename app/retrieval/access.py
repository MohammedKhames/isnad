"""Who may see what — turned into a Qdrant filter that is applied INSIDE the search.

Rule: a chunk is visible only if
      chunk.tenant == user.tenant   AND   chunk.access_level <= user.clearance
"""
from __future__ import annotations

from dataclasses import dataclass

from qdrant_client import models


@dataclass(frozen=True)
class AccessScope:
    tenant: str
    clearance: int

    @classmethod
    def for_user(cls, user) -> "AccessScope":
        return cls(tenant=user.tenant, clearance=user.clearance)

    def to_filter(self) -> models.Filter:
        return models.Filter(must=[
            models.FieldCondition(key="tenant", match=models.MatchValue(value=self.tenant)),
            models.FieldCondition(key="access_level", range=models.Range(lte=self.clearance)),
        ])
