# AGENTS.md — Engineering Rules for DAILY BREW

1. **Preserve `baseline.py` Behavior**:
   - Keep `baseline.py` unoptimized: it must load all files from `kb/*`, format the original `SYSTEM_PROMPT`, and call `call_llm(system, user)` directly without retrieval, caching, or shortcuts.
2. **Knowledge Base Integrity**:
   - Never alter or remove the facts/numbers in `kb/kb-001.json` through `kb/kb-005.json` (2–6°C, 7 days opened, 4 weeks beans, 1:8 cold brew 12–16 hours, medical doctor referral, 1–2 days ship / 3–7 days delivery, 150 mg cold brew / 60 mg instant caffeine).
3. **Product & Offer Configuration**:
   - Keep Classic Cold Brew (`data/products/classic-cold-brew.json`) at ₹540 selling price / ₹600 MRP, 200 ml × 6 pack.
   - Keep offer dates in `data/offers.json`; never hardcode offer dates or product descriptions in HTML/JS.
4. **Strict Integrity on AI Telemetry**:
   - Never fabricate AI responses, token counts, latencies, or costs.
   - Only report provider-returned usage metrics (`usageMetadata` / `usage`).
   - Do not count cache hits or order shortcuts as paid LLM calls.
5. **Security & Privacy**:
   - Never commit `.env` or hardcode API keys.
   - Do not store unnecessary PII in SQLite (`query_logs` stores only hashed/preview questions and telemetry).
6. **Verification**:
   - Run `python -m pytest -v` after any backend, KB, or data change.
