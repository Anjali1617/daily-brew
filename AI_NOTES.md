# AI Engineering Notes (`AI_NOTES.md`)

## 1. Architecture: Baseline vs Improved Brew Buddy

### Baseline (`baseline.py`)
- Preserves the exact starter structure: reads every file in `kb/*`, injects the full knowledge base into `SYSTEM_PROMPT`, and calls `backend.llm_provider.call_llm(system, user)`.
- No retrieval filtering, no SQLite caching, and no order-status shortcut.
- Every question pays the full KB context token cost.

### Improved Assistant (`backend/assistant.py`)
Implements three independent, unit-tested optimizations while preserving answer quality and safety:

1. **Order-Status & Safety Shortcuts (`is_order_status_query`)**:
   - Detects direct order tracking questions in English and Hinglish (e.g., `"Where is my order?"`, `"My order hasn't arrived. What should I do?"`, `"Mera order kahan hai?"`) and returns the fixed support handoff without calling the LLM (`0` input/output tokens).
   - Frustrated complaints containing complaint sentiment (e.g., `"Your service is terrible! My coffee hasn't arrived."`) bypass the blunt shortcut so they receive an empathetic, KB-grounded support response.
   - Prompt-injection probes and simple greetings are also handled locally without unnecessary LLM calls.

2. **SQLite Response Caching (`backend/cache.py`)**:
   - Normalizes questions (lowercase, strip punctuation, collapse whitespace) and hashes `(kb_hash + normalized_question)` into `kb_cache`.
   - Any modification to `kb/*.json` changes `kb_hash`, automatically invalidating stale cached responses.
   - Failed requests (`LLMProviderError` or empty answers) are never cached.

3. **Top-K KB Retrieval (`backend/retrieval.py`)**:
   - Uses BM25 scoring + explicit keyword/phrase boosts + a targeted Hinglish-to-English query expansion dictionary (`kitne din`, `chalega`, `fridge mein`, `kaise store karein`, etc.).
   - Selects only the top 2–3 entries (`top_k=3`, minimum relevance threshold `0.75`) so the LLM prompt stays compact.
   - Out-of-domain queries (e.g., `"Who won the IPL?"`) score below threshold and trigger a safe off-topic fallback without an LLM call.

---

## 2. Safety & Grounding Controls

- Strict system instruction grounding answers exclusively in supplied KB excerpts.
- Explicit medical guardrail (`kb-003` + system prompt): never gives medical advice; advises consulting a doctor for pregnancy, heart conditions, or medication.
- Never invents prices, shipping windows, or unavailable products (e.g., `kb-006` clarifies Daily Brew does not sell coffee machines).
- Never claims to have checked a real order.
- Timeout (`25s`), HTTP `429` rate-limit, `401/403` auth, network, and empty-response handling in `backend/llm_provider.py` ensure failed calls never crash FastAPI or pollute the cache.

---

## 3. Pricing & Cost Calculation Model

Formula used across `backend/llm_provider.py` and `backend/evaluation.py`:

```text
Cost (INR) = ((Input Tokens × Input Price per 1M) + (Output Tokens × Output Price per 1M))
             ÷ 1,000,000 × USD_TO_INR
```

Documented default configuration (`.env.example`):
- **Provider**: `gemini` (configurable to `groq`)
- **Default Low-Cost Model**: `gemini-2.5-flash-lite` (alternative Groq low-cost tier: `openai/gpt-oss-20b` at `$0.17 / 1M` input and `$0.36 / 1M` output)
- **Gemini 2.5 Flash-Lite Pricing** (Pricing date: `2026-03`):
  - Input token price: `$0.10 / 1M tokens`
  - Output token price: `$0.40 / 1M tokens`
- **Exchange rate (`USD_TO_INR`)**: `86.0` (configurable via `.env`)

---

## 4. Live Evaluation Status

- **Current Status**: `Pending API Key Configuration`.
- No `GEMINI_API_KEY` or `GROQ_API_KEY` is present in the local environment/workspace, so live provider calls were **not** executed and **no token counts, latencies, or LLM answers were fabricated** (`results/comparison.json` records `status: "pending"`).
- **Exact command to run the 15-question live comparison after adding an API key to `.env`**:
  ```bash
  python -m backend.evaluation
  ```
