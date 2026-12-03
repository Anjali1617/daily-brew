"""Automated tests for BM25 + keyword KB retrieval and Hinglish expansion."""

from pathlib import Path

from backend.retrieval import load_kb_entries, retrieve_relevant_entries


def test_kb_has_15_to_20_entries_including_original_five():
    entries, kb_hash = load_kb_entries()
    ids = {e.id for e in entries}
    assert 15 <= len(entries) <= 20
    for req_id in ("kb-001", "kb-002", "kb-003", "kb-004", "kb-005"):
        assert req_id in ids
    assert len(kb_hash) == 64


def test_retrieval_relevance_english():
    brew_hits, _ = retrieve_relevant_entries("How do I make cold brew at home?", top_k=3)
    assert any(e.id == "kb-002" for e in brew_hits)

    caffeine_hits, _ = retrieve_relevant_entries("How much caffeine is in one 200 ml bottle?", top_k=3)
    assert any(e.id == "kb-005" for e in caffeine_hits)

    refund_hits, _ = retrieve_relevant_entries("How can I get a refund?", top_k=3)
    assert any(e.id == "kb-015" for e in refund_hits)

    machine_hits, _ = retrieve_relevant_entries("Does Daily Brew sell coffee machines?", top_k=3)
    assert any(e.id == "kb-006" for e in machine_hits)


def test_retrieval_relevance_hinglish():
    hits_days, _ = retrieve_relevant_entries("Cold brew kitne din chalega?", top_k=3)
    assert any(e.id in ("kb-001", "kb-018") for e in hits_days)

    hits_fridge, _ = retrieve_relevant_entries("Coffee ko fridge mein kaise store karein?", top_k=3)
    assert any(e.id == "kb-001" for e in hits_fridge)


def test_off_topic_returns_no_entries():
    hits, _ = retrieve_relevant_entries("Who won the IPL?", top_k=3)
    assert hits == []


def test_missing_kb_directory_safe(tmp_path: Path):
    entries, kb_hash = load_kb_entries(tmp_path / "missing_kb")
    assert entries == []
    assert kb_hash == "empty_kb"
