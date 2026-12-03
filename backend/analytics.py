"""Analytics aggregation over SQLite query logs and evaluation results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from backend.database import get_connection, init_db
from backend.llm_provider import get_model_pricing, get_provider_config

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_COMPARISON_PATH = _PROJECT_ROOT / "results" / "comparison.json"


def get_analytics_summary(db_path: Optional[str | Path] = None) -> dict[str, Any]:
    """Compute live analytics metrics strictly from SQLite query_logs."""
    init_db(db_path)
    cfg = get_provider_config()
    pricing = get_model_pricing()

    with get_connection(db_path) as conn:
        agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total_questions,
                SUM(CASE WHEN llm_called = 1 THEN 1 ELSE 0 END) AS total_llm_calls,
                SUM(CASE WHEN cache_hit = 1 THEN 1 ELSE 0 END) AS cache_hits,
                SUM(CASE WHEN cache_hit = 0 AND shortcut_used = 0 THEN 1 ELSE 0 END) AS cache_misses,
                SUM(CASE WHEN shortcut_used = 1 THEN 1 ELSE 0 END) AS order_shortcuts,
                SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS error_count,
                COALESCE(SUM(CASE WHEN llm_called = 1 AND input_tokens IS NOT NULL THEN input_tokens ELSE 0 END), 0) AS total_input_tokens,
                COALESCE(SUM(CASE WHEN llm_called = 1 AND output_tokens IS NOT NULL THEN output_tokens ELSE 0 END), 0) AS total_output_tokens,
                AVG(CASE WHEN llm_called = 1 AND input_tokens IS NOT NULL THEN input_tokens END) AS avg_input_tokens,
                AVG(CASE WHEN llm_called = 1 AND output_tokens IS NOT NULL THEN output_tokens END) AS avg_output_tokens,
                AVG(latency_s) AS avg_latency_s,
                COALESCE(SUM(estimated_cost_inr), 0.0) AS estimated_api_cost_inr
            FROM query_logs
            """
        ).fetchone()

        cache_rows = conn.execute("SELECT COUNT(*) AS cached_entries FROM kb_cache").fetchone()

        recent_rows = conn.execute(
            """
            SELECT id, mode, question_preview, status, cache_hit, shortcut_used,
                   llm_called, retrieved_ids, input_tokens, output_tokens,
                   latency_s, estimated_cost_inr, error_code, created_at
            FROM query_logs
            ORDER BY id DESC
            LIMIT 20
            """
        ).fetchall()

    total_questions = int(agg["total_questions"] or 0)
    total_llm_calls = int(agg["total_llm_calls"] or 0)
    cache_hits = int(agg["cache_hits"] or 0)
    cache_misses = int(agg["cache_misses"] or 0)
    order_shortcuts = int(agg["order_shortcuts"] or 0)
    error_count = int(agg["error_count"] or 0)

    cache_candidates = cache_hits + cache_misses
    cache_hit_rate = round((cache_hits / cache_candidates) * 100.0, 2) if cache_candidates > 0 else 0.0

    recent_queries: list[dict[str, Any]] = []
    for r in recent_rows:
        try:
            r_ids = json.loads(r["retrieved_ids"]) if r["retrieved_ids"] else []
        except (ValueError, TypeError):
            r_ids = []
        recent_queries.append(
            {
                "id": r["id"],
                "mode": r["mode"],
                "question_preview": r["question_preview"],
                "status": r["status"],
                "cache_hit": bool(r["cache_hit"]),
                "shortcut_used": bool(r["shortcut_used"]),
                "llm_called": bool(r["llm_called"]),
                "retrieved_ids": r_ids,
                "input_tokens": r["input_tokens"],
                "output_tokens": r["output_tokens"],
                "latency_s": round(float(r["latency_s"] or 0.0), 3),
                "estimated_cost_inr": round(float(r["estimated_cost_inr"] or 0.0), 6),
                "error_code": r["error_code"],
                "created_at": r["created_at"],
            }
        )

    return {
        "has_data": total_questions > 0,
        "total_questions": total_questions,
        "total_llm_calls": total_llm_calls,
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "cache_hit_rate": cache_hit_rate,
        "cached_entries_count": int(cache_rows["cached_entries"] or 0),
        "order_shortcuts": order_shortcuts,
        "error_count": error_count,
        "total_input_tokens": int(agg["total_input_tokens"] or 0),
        "total_output_tokens": int(agg["total_output_tokens"] or 0),
        "average_input_tokens": round(float(agg["avg_input_tokens"]), 1) if agg["avg_input_tokens"] is not None else None,
        "average_output_tokens": round(float(agg["avg_output_tokens"]), 1) if agg["avg_output_tokens"] is not None else None,
        "average_latency_s": round(float(agg["avg_latency_s"]), 3) if agg["avg_latency_s"] is not None else None,
        "estimated_api_cost_inr": round(float(agg["estimated_api_cost_inr"] or 0.0), 6),
        "active_provider": cfg.provider,
        "active_model": cfg.model,
        "pricing": pricing,
        "recent_queries": recent_queries,
    }


def load_saved_evaluation(comparison_path: Optional[Path] = None) -> dict[str, Any]:
    """Load saved baseline vs improved evaluation comparison if available."""
    path = comparison_path or _COMPARISON_PATH
    if not path.exists():
        return {
            "status": "pending",
            "message": "No evaluation run has been saved yet. Configure an API key in .env and run: python -m backend.evaluation",
            "comparison": [],
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data
    except (OSError, ValueError):
        return {
            "status": "pending",
            "message": "Evaluation comparison file is unreadable or empty.",
            "comparison": [],
        }
