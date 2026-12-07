"""DEV ONLY — wipe the database tables and the Qdrant collection, then recreate empty tables.

Needed once in Step 14 because the documents table got new columns (tenant,
access_level, uploaded_by) and old chunks have no tenant. In a real project a
migration tool (Alembic) would change the table without losing data.

Run:  uv run python scripts/reset_dev.py --yes
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import models  # noqa: E402,F401 — registers the tables
from app.db import Base, _engine, init_db  # noqa: E402
from app.retrieval.vector_store import COLLECTION, get_client  # noqa: E402

if "--yes" not in sys.argv:
    sys.exit("This deletes ALL documents, users and chunks. Run again with --yes to confirm.")

Base.metadata.drop_all(_engine())
init_db()
client = get_client()
if client.collection_exists(COLLECTION):
    client.delete_collection(COLLECTION)
print("Database tables recreated (empty) and Qdrant collection deleted.")
