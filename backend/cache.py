"""SQLite-backed response cache with question normalization and KB invalidation."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.database import get_connection, init_db


def normalize_question(question: str) -> str:
    """Normalize a question string for deterministic cache matching."""
    cleaned = re.sub(r"[^\w\s]", " ", question.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def make_cache_key(normalized_question: str, kb_hash: str) -> str:
    """Create a cache key incorporating both question text and KB version hash."""
    raw = f"{kb_hash}:{normalized_question}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached_answer(
    question: str,
    kb_hash: str,
    db_path: Optional[str | Path] = None,
) -> Optional[dict[str, object]]:
    """Return cached response dict if present for the current KB hash, else None."""
    init_db(db_path)
    norm = normalize_question(question)
    if not norm:
        return None
    cache_key = make_cache_key(norm, kb_hash)

    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT cache_key, answer, retrieved_ids, kb_hash, hit_count
            FROM kb_cache
            WHERE cache_key = ? AND kb_hash = ?
            """,
            (cache_key, kb_hash),
        ).fetchone()
        if row is None:
            return None

        conn.execute(
            "UPDATE kb_cache SET hit_count = hit_count + 1 WHERE cache_key = ?",
            (cache_key,),
        )

    try:
        retrieved_ids = json.loads(row["retrieved_ids"])
    except (ValueError, TypeError):
        retrieved_ids = []

    return {
        "answer": row["answer"],
        "retrieved_ids": retrieved_ids,
        "cache_key": row["cache_key"],
    }


def set_cached_answer(
    question: str,
    answer: str,
    retrieved_ids: list[str],
    kb_hash: str,
    db_path: Optional[str | Path] = None,
) -> None:
    """Persist a successful answer in SQLite cache."""
    if not answer or not answer.strip():
        return
    init_db(db_path)
    norm = normalize_question(question)
    if not norm:
        return
    cache_key = make_cache_key(norm, kb_hash)
    now = datetime.now(timezone.utc).isoformat()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO kb_cache (cache_key, normalized_question, answer, retrieved_ids, kb_hash, created_at, hit_count)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(cache_key) DO UPDATE SET
                answer = excluded.answer,
                retrieved_ids = excluded.retrieved_ids,
                kb_hash = excluded.kb_hash,
                created_at = excluded.created_at
            """,
            (cache_key, norm, answer.strip(), json.dumps(retrieved_ids), kb_hash, now),
        )


def invalidate_cache(db_path: Optional[str | Path] = None, stale_only_kb_hash: Optional[str] = None) -> int:
    """Delete cached entries (all or only those not matching stale_only_kb_hash)."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        if stale_only_kb_hash:
            cur = conn.execute("DELETE FROM kb_cache WHERE kb_hash != ?", (stale_only_kb_hash,))
        else:
            cur = conn.execute("DELETE FROM kb_cache")
        return cur.rowcount
