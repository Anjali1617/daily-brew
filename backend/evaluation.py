"""Baseline vs Improved 15-question evaluation runner and comparison builder."""

from __future__ import annotations

import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from backend.assistant import answer_baseline_mode, answer_improved
from backend.llm_provider import calculate_cost_inr, get_model_pricing, get_provider_config

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_QUESTIONS_PATH = _PROJECT_ROOT / "eval" / "questions.txt"
_RESULTS_DIR = _PROJECT_ROOT / "results"


def _run_with_rate_limit_retry(
    fn: Callable[[], dict[str, Any]],
    *,
    label: str,
    max_retries: int = 5,
    retry_wait_s: float = 20.0,
) -> dict[str, Any]:
    """Execute one evaluation call, retrying politely on HTTP 429 rate limits."""
    res = fn()
    attempt = 0
    while res.get("error") == "rate_limit" and attempt < max_retries:
        attempt += 1
        header_wait = res.get("retry_after_s")
        wait = float(header_wait) + 1.0 if isinstance(header_wait, (int, float)) and retry_wait_s > 0 else (
            retry_wait_s + (attempt - 1) * 5.0
        )
        print(f"  [{label}] TPM limit reached; waiting {int(wait)}s before retry {attempt}/{max_retries}...")
        if wait > 0:
            time.sleep(wait)
        res = fn()

    if res.get("error"):
        print(f"  -> error={res.get('error')}")
    elif res.get("shortcut_used"):
        print(f"  -> shortcut (0 tokens, {res.get('latency_s')}s)")
    elif not res.get("llm_called"):
        print(f"  -> fallback (0 tokens, {res.get('latency_s')}s)")
    else:
        print(f"  -> OK ({res.get('input_tokens')} in / {res.get('output_tokens')} out, {res.get('latency_s')}s)")
    return res


def load_eval_questions(questions_path: Optional[Path] = None) -> list[str]:
    """Load the 15 evaluation questions from eval/questions.txt."""
    path = questions_path or _QUESTIONS_PATH
    if not path.exists():
        raise FileNotFoundError(f"Evaluation questions file not found: {path}")
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _summarize_runs(version_label: str, rows: list[dict[str, Any]], model: str, provider: str) -> dict[str, Any]:
    total_q = len(rows)
    llm_rows = [r for r in rows if r.get("llm_called") and r.get("error") is None]
    token_in_vals = [r["input_tokens"] for r in llm_rows if isinstance(r.get("input_tokens"), int)]
    token_out_vals = [r["output_tokens"] for r in llm_rows if isinstance(r.get("output_tokens"), int)]
    latencies = [float(r["latency_s"]) for r in rows if isinstance(r.get("latency_s"), (int, float)) and r.get("error") is None]
    errors = [r for r in rows if r.get("error") is not None]

    total_cost_inr = sum(
        calculate_cost_inr(r.get("input_tokens"), r.get("output_tokens"), model=model, provider=provider)
        for r in llm_rows
    )

    avg_in = round(sum(token_in_vals) / len(token_in_vals), 1) if token_in_vals else None
    avg_out = round(sum(token_out_vals) / len(token_out_vals), 1) if token_out_vals else None
    avg_lat = round(sum(latencies) / len(latencies), 3) if latencies else None
    cost_per_1000 = round((total_cost_inr / total_q) * 1000.0, 2) if (total_q > 0 and not errors) else None

    return {
        "version": version_label,
        "total_questions": total_q,
        "llm_calls": len(llm_rows),
        "cache_hits": sum(1 for r in rows if r.get("cache_hit")),
        "order_shortcuts": sum(1 for r in rows if r.get("shortcut_used")),
        "errors": len(errors),
        "average_input_tokens": avg_in,
        "average_output_tokens": avg_out,
        "total_input_tokens": sum(token_in_vals) if token_in_vals else 0,
        "total_output_tokens": sum(token_out_vals) if token_out_vals else 0,
        "total_cost_inr": round(total_cost_inr, 6),
        "estimated_cost_per_1000_inr": cost_per_1000,
        "average_latency_s": avg_lat,
        "good_answers_out_of_15": None,
        "manual_review_note": "Review outputs against eval/expected.md to score Good answers out of 15.",
    }


def run_full_evaluation(
    *,
    questions_path: Optional[Path] = None,
    results_dir: Optional[Path] = None,
    log_to_app_db: bool = False,
    retry_wait_s: float = 20.0,
    pace_delay_s: float = 1.0,
) -> dict[str, Any]:
    """Run both Baseline and Improved assistants over all 15 questions and persist JSON reports."""
    questions = load_eval_questions(questions_path)
    out_dir = results_dir or _RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    cfg = get_provider_config()
    pricing = get_model_pricing()

    # Groq Free Tier caps text models around 8,000 TPM (~3 Baseline calls/min),
    # whereas Improved sends ~400 input tokens/call. Pacing Baseline prevents 429 bursts.
    baseline_pace_s = 20.0 if (cfg.provider == "groq" and pace_delay_s > 0) else pace_delay_s
    improved_pace_s = 2.5 if (cfg.provider == "groq" and pace_delay_s > 0) else pace_delay_s

    if cfg.provider == "groq" and baseline_pace_s > 1.0:
        print(
            "Running 15-question evaluation on Groq. "
            "Because Baseline sends full KB (~2,350 tokens/call) against Groq's 8,000 TPM cap, "
            "Baseline paces ~20s between calls (~4-5 min total), while Improved runs fast."
        )

    baseline_results: list[dict[str, Any]] = []
    total_q = len(questions)
    for idx, q in enumerate(questions, start=1):
        print(f"[Baseline {idx}/{total_q}] {q}")
        res = _run_with_rate_limit_retry(
            lambda q=q: answer_baseline_mode(q, log_to_db=log_to_app_db),
            label=f"Baseline {idx}/{total_q}",
            retry_wait_s=retry_wait_s,
        )
        baseline_results.append(res)
        if idx < total_q and baseline_pace_s > 0:
            # First 2 calls fit within initial TPM burst; pace subsequent calls smoothly
            wait_s = 1.0 if idx < 2 else baseline_pace_s
            time.sleep(wait_s)

    if pace_delay_s > 0 and retry_wait_s > 0:
        print("Waiting 20s before Improved pass so Groq TPM window resets...")
        time.sleep(20.0)

    # Use a fresh temporary SQLite DB for the improved evaluation pass so the
    # 15 unique questions measure genuine cold retrieval + shortcut behavior.
    improved_results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        eval_db = Path(tmpdir) / "eval_cache.db"
        for idx, q in enumerate(questions, start=1):
            print(f"[Improved {idx}/{total_q}] {q}")
            res = _run_with_rate_limit_retry(
                lambda q=q: answer_improved(q, db_path=eval_db, log_to_db=log_to_app_db),
                label=f"Improved {idx}/{total_q}",
                retry_wait_s=retry_wait_s,
            )
            improved_results.append(res)
            if res.get("llm_called") and idx < total_q and improved_pace_s > 0:
                time.sleep(improved_pace_s)

    baseline_summary = _summarize_runs("Baseline", baseline_results, cfg.model, cfg.provider)
    improved_summary = _summarize_runs("Improved", improved_results, cfg.model, cfg.provider)

    any_errors = baseline_summary["errors"] > 0 or improved_summary["errors"] > 0
    status = "partial_or_pending_credentials" if any_errors else "completed"

    comparison_payload: dict[str, Any] = {
        "status": status,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "provider": cfg.provider,
        "model": cfg.model,
        "pricing": pricing,
        "command": "python -m backend.evaluation",
        "comparison": [baseline_summary, improved_summary],
        "baseline_results": baseline_results,
        "improved_results": improved_results,
    }

    (out_dir / "results_baseline.json").write_text(
        json.dumps(baseline_results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "results_improved.json").write_text(
        json.dumps(improved_results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "comparison.json").write_text(
        json.dumps(comparison_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return comparison_payload


if __name__ == "__main__":
    report = run_full_evaluation(log_to_app_db=False)
    print(f"Evaluation status: {report['status']}")
    for row in report["comparison"]:
        print(
            f"- {row['version']}: llm_calls={row['llm_calls']}, "
            f"avg_in={row['average_input_tokens']}, avg_out={row['average_output_tokens']}, "
            f"cost_per_1000_inr={row['estimated_cost_per_1000_inr']}, "
            f"avg_latency_s={row['average_latency_s']}, errors={row['errors']}"
        )
