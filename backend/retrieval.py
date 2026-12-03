"""Lightweight BM25 + keyword retrieval over Daily Brew JSON knowledge base."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_KB_DIR = _PROJECT_ROOT / "kb"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "me", "my", "of", "on",
    "or", "our", "please", "should", "someone", "that", "the", "their",
    "this", "to", "use", "what", "when", "where", "which", "who", "will",
    "with", "you", "your",
}

# Maps common Hinglish coffee/support terms into English KB terms so bilingual
# questions retrieve the exact matching KB documents without extra LLM calls.
_HINGLISH_SYNONYMS: dict[str, list[str]] = {
    "kitne": ["how", "many", "days"],
    "din": ["days", "last", "shelf"],
    "chalega": ["last", "fresh", "days", "opened", "storage", "shelf"],
    "chalegi": ["last", "fresh", "days", "opened", "storage"],
    "fridge": ["fridge", "refrigerate", "refrigerated", "storage"],
    "mein": ["in"],
    "kaise": ["how"],
    "karein": ["store", "make", "do"],
    "karen": ["store", "make", "do"],
    "rakhe": ["store", "storage", "keep"],
    "rakhein": ["store", "storage", "keep"],
    "kahan": ["where", "status"],
    "mera": ["my"],
    "kab": ["when", "delivery", "time"],
    "aayega": ["arrive", "delivery"],
    "milega": ["delivery", "available"],
    "paise": ["price", "refund", "payment"],
    "wapas": ["refund", "return"],
    "peena": ["drink"],
    "chahiye": ["should"],
    "coffee": ["coffee"],
    "cold": ["cold"],
    "brew": ["brew"],
}


@dataclass(frozen=True)
class KBEntry:
    """Single knowledge base entry loaded from JSON."""

    id: str
    topic: str
    title: str
    keywords: list[str]
    text: str


def tokenize(text: str, expand_hinglish: bool = False) -> list[str]:
    """Tokenize text into normalized lowercase terms."""
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    tokens: list[str] = []
    for tok in raw_tokens:
        if tok in _STOPWORDS:
            continue
        tokens.append(tok)
        if expand_hinglish and tok in _HINGLISH_SYNONYMS:
            for syn in _HINGLISH_SYNONYMS[tok]:
                if syn not in _STOPWORDS:
                    tokens.append(syn)
    return tokens


def load_kb_entries(kb_dir: Optional[str | Path] = None) -> tuple[list[KBEntry], str]:
    """Load all JSON KB entries and compute a deterministic content hash."""
    directory = Path(kb_dir) if kb_dir is not None else _DEFAULT_KB_DIR
    if not directory.exists():
        return [], "empty_kb"

    entries: list[KBEntry] = []
    hasher = hashlib.sha256()

    for path in sorted(directory.glob("*.json")):
        try:
            raw = path.read_text(encoding="utf-8")
            hasher.update(path.name.encode("utf-8"))
            hasher.update(raw.encode("utf-8"))
            data = json.loads(raw)
        except (OSError, ValueError):
            continue

        entry_id = str(data.get("id") or path.stem).strip()
        topic = str(data.get("topic") or "general").strip()
        title = str(data.get("title") or topic).strip()
        text = str(data.get("text") or "").strip()
        raw_keywords = data.get("keywords") or []
        keywords = [str(k).strip().lower() for k in raw_keywords if str(k).strip()]
        if entry_id and text:
            entries.append(
                KBEntry(
                    id=entry_id,
                    topic=topic,
                    title=title,
                    keywords=keywords,
                    text=text,
                )
            )

    return entries, hasher.hexdigest()


def retrieve_relevant_entries(
    question: str,
    top_k: int = 3,
    min_score: float = 0.75,
    kb_dir: Optional[str | Path] = None,
) -> tuple[list[KBEntry], str]:
    """Score KB entries using BM25 + keyword boosts and return top 2–3 entries."""
    entries, kb_hash = load_kb_entries(kb_dir)
    if not entries:
        return [], kb_hash

    query_tokens = tokenize(question, expand_hinglish=True)
    if not query_tokens:
        return [], kb_hash

    # Build corpus documents combining title, topic, keywords, and body text.
    docs_tokens: list[list[str]] = []
    for entry in entries:
        combined = f"{entry.topic} {entry.title} {' '.join(entry.keywords)} {entry.text}"
        docs_tokens.append(tokenize(combined, expand_hinglish=False))

    num_docs = len(docs_tokens)
    avg_dl = sum(len(d) for d in docs_tokens) / max(1, num_docs)

    df: dict[str, int] = {}
    for doc in docs_tokens:
        for term in set(doc):
            df[term] = df.get(term, 0) + 1

    k1 = 1.5
    b = 0.75
    q_lower = question.lower()
    unique_q_tokens = set(query_tokens)

    scored: list[tuple[float, KBEntry]] = []
    for entry, doc_toks in zip(entries, docs_tokens):
        dl = max(1, len(doc_toks))
        tf_map: dict[str, int] = {}
        for t in doc_toks:
            tf_map[t] = tf_map.get(t, 0) + 1

        score = 0.0
        for qt in unique_q_tokens:
            tf = tf_map.get(qt, 0)
            if tf == 0:
                continue
            doc_freq = df.get(qt, 0)
            idf = math.log(1.0 + (num_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            denom = tf + k1 * (1.0 - b + b * (dl / avg_dl))
            score += idf * ((tf * (k1 + 1.0)) / denom)

        # Phrase and explicit keyword boosts for crisp matching.
        for kw in entry.keywords:
            if " " in kw and kw in q_lower:
                score += 1.5
            elif kw in unique_q_tokens:
                score += 0.35

        # Brand-only words ("daily", "brew", "coffee") shouldn't pull unrelated
        # docs past the threshold if no specific intent term matched.
        meaningful_overlap = unique_q_tokens.intersection(set(doc_toks)) - {"daily", "brew", "coffee"}
        if not meaningful_overlap:
            score = min(score, 0.4)

        if score >= min_score:
            scored.append((score, entry))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [entry for _, entry in scored[:top_k]], kb_hash
