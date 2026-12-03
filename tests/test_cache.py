"""Automated tests for SQLite caching, normalization, and KB invalidation."""

from pathlib import Path

from backend.cache import (
    get_cached_answer,
    invalidate_cache,
    normalize_question,
    set_cached_answer,
)


def test_question_normalization():
    assert normalize_question("  How do I make   cold brew at home?! ") == "how do i make cold brew at home"


def test_cache_miss_then_hit_and_invalidation(tmp_path: Path):
    db_path = tmp_path / "cache_test.db"
    kb_v1 = "hash_v1"
    kb_v2 = "hash_v2"

    # Initial miss
    assert get_cached_answer("How much caffeine in 200 ml?", kb_v1, db_path=db_path) is None

    # Store answer
    set_cached_answer(
        "How much caffeine in 200 ml?",
        "About 150 mg caffeine per 200 ml bottle.",
        retrieved_ids=["kb-005"],
        kb_hash=kb_v1,
        db_path=db_path,
    )

    # Hit even with different casing/punctuation
    hit = get_cached_answer("how much caffeine in 200 ml!", kb_v1, db_path=db_path)
    assert hit is not None
    assert "150 mg" in str(hit["answer"])
    assert hit["retrieved_ids"] == ["kb-005"]

    # Automatic invalidation when KB hash changes
    assert get_cached_answer("How much caffeine in 200 ml?", kb_v2, db_path=db_path) is None

    # Explicit invalidation
    deleted = invalidate_cache(db_path=db_path)
    assert deleted >= 1
    assert get_cached_answer("How much caffeine in 200 ml?", kb_v1, db_path=db_path) is None


def test_empty_answer_not_cached(tmp_path: Path):
    db_path = tmp_path / "cache_empty.db"
    set_cached_answer("Test question", "   ", retrieved_ids=[], kb_hash="h1", db_path=db_path)
    assert get_cached_answer("Test question", "h1", db_path=db_path) is None
