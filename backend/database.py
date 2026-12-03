"""SQLite database initialization and query/cache data access helpers."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_db_path(db_path: Optional[str | Path] = None) -> Path:
    """Resolve the SQLite database path."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("DATABASE_PATH", "").strip()
    if env_path:
        p = Path(env_path)
        return p if p.is_absolute() else _PROJECT_ROOT / p
    return _PROJECT_ROOT / "daily_brew.db"


@contextmanager
def get_connection(db_path: Optional[str | Path] = None) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection with row_factory enabled."""
    resolved = get_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[str | Path] = None) -> None:
    """Create database tables and indexes if they do not exist."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS kb_cache (
                cache_key TEXT PRIMARY KEY,
                normalized_question TEXT NOT NULL,
                answer TEXT NOT NULL,
                retrieved_ids TEXT NOT NULL,
                kb_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                hit_count INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_kb_cache_kb_hash
                ON kb_cache (kb_hash);

            CREATE TABLE IF NOT EXISTS query_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mode TEXT NOT NULL,
                question_hash TEXT NOT NULL,
                question_preview TEXT NOT NULL,
                answer TEXT NOT NULL,
                status TEXT NOT NULL,
                cache_hit INTEGER NOT NULL DEFAULT 0,
                shortcut_used INTEGER NOT NULL DEFAULT 0,
                llm_called INTEGER NOT NULL DEFAULT 0,
                retrieved_ids TEXT,
                provider TEXT,
                model TEXT,
                input_tokens INTEGER,
                output_tokens INTEGER,
                latency_s REAL NOT NULL,
                estimated_cost_inr REAL NOT NULL DEFAULT 0.0,
                error_code TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_query_logs_created_at
                ON query_logs (created_at);

            CREATE INDEX IF NOT EXISTS idx_query_logs_mode
                ON query_logs (mode);

            CREATE INDEX IF NOT EXISTS idx_query_logs_status
                ON query_logs (status);
            """
        )
