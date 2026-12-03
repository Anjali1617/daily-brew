# DAILY BREW — AI-Powered Coffee E-Commerce & Customer Support Platform

A full-stack specialty coffee e-commerce website and cost-optimized AI support platform built with **FastAPI**, **SQLite**, **HTML5/CSS3/Vanilla JS**, and configurable **Gemini / Groq** LLM integration.

---

## Project Architecture

```text
daily-brew/
├── baseline.py                  # Unoptimized baseline (loads full kb/*, calls call_llm directly)
├── backend/
│   ├── main.py                  # FastAPI server serving frontend pages + REST/AI APIs
│   ├── llm_provider.py          # Configurable Gemini / Groq client with real token & error handling
│   ├── retrieval.py             # BM25 + keyword + Hinglish retrieval (top 2–3 KB entries)
│   ├── cache.py                 # SQLite response cache with normalization & KB-hash invalidation
│   ├── assistant.py             # Improved Brew Buddy (order shortcut -> cache -> retrieval -> LLM)
│   ├── database.py              # SQLite schema & connection helpers
│   ├── analytics.py             # Live SQLite telemetry & evaluation loader
│   └── evaluation.py            # 15-question Baseline vs Improved benchmark runner
├── data/
│   ├── offers.json              # Date-validated promotional offer configuration (BREW15)
│   └── products/
│       ├── classic-cold-brew.json   # ₹540 selling price / ₹600 MRP (200 ml × 6 pack)
│       └── hazelnut-cold-brew.json  # ₹590 selling price / ₹660 MRP (200 ml × 6 pack)
├── kb/                          # 18 JSON knowledge base entries (original 5 + 13 additional)
├── eval/
│   ├── questions.txt            # 15 evaluation questions (normal, medical, off-topic, angry, Hinglish)
│   └── expected.md              # Manual evaluation rubric
├── results/
│   └── comparison.json          # Baseline vs Improved benchmark comparison output
├── frontend/
│   ├── index.html               # Home page
│   ├── products.html            # Product catalog
│   ├── product.html             # Single reusable JSON-driven product template
│   ├── brew-buddy.html          # Brew Buddy AI support console
│   ├── analytics.html           # Live SQLite + benchmark analytics dashboard
│   └── static/                  # Editorial CSS, modular JS, and cohesive coffee photography
└── tests/                       # 23 automated Pytest unit & FastAPI TestClient tests
```

---

## Quick Start

### 1. Install Dependencies
```bash
python -m pip install -r requirements.txt
```

### 2. Configure Environment (`.env`)
Copy `.env.example` to `.env` and add your Gemini or Groq API key:
```bash
copy .env.example .env
```
Edit `.env`:
```env
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash-lite
GEMINI_API_KEY=your_api_key_here
USD_TO_INR=86.0
```
*(Or set `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-20b`, and `GROQ_API_KEY=...`.)*

### 3. Run the Application
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open in your browser:
- **Home**: `http://127.0.0.1:8000/`
- **Products**: `http://127.0.0.1:8000/products`
- **Product Details**: `http://127.0.0.1:8000/product?id=classic-cold-brew`
- **Brew Buddy AI**: `http://127.0.0.1:8000/brew-buddy`
- **Analytics**: `http://127.0.0.1:8000/analytics`

### 4. Run Automated Tests
```bash
python -m pytest -v
```

### 5. Run the 15-Question Baseline vs Improved Evaluation
Once `.env` has a valid `GEMINI_API_KEY` or `GROQ_API_KEY`:
```bash
python -m backend.evaluation
```
This runs both `baseline.py` and the improved assistant on `eval/questions.txt` and writes:
- `results/results_baseline.json`
- `results/results_improved.json`
- `results/comparison.json`

To also run the standalone original baseline script:
```bash
python baseline.py
```

---

## API Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Service health and configured provider/model status |
| `GET /api/products` | List all products loaded dynamically from `data/products/*.json` |
| `GET /api/products/{product_id}` | Fetch a single product (404 if missing) |
| `GET /api/offers` | Evaluate active promotional offer based on `enabled`, `start_date`, `end_date` |
| `POST /api/chat` | Brew Buddy chat (`mode`: `"improved"` default, or `"baseline"` for comparison) |
| `GET /api/analytics` | Live SQLite telemetry + saved evaluation summary |
| `GET /api/evaluation/results` | Saved 15-question comparison JSON |
| `POST /api/evaluation/run` | Trigger live 15-question evaluation (requires configured API key) |

---

## Five-Minute Video Walkthrough Guide

1. **0:00 – 1:00 | Part A — Editorial Storefront & Dynamic JSON Catalog**:
   - Show Home (`/`), the dynamic `FLAT 15% OFF / BREW15` strip from `data/offers.json`, and `/products`.
   - Open `/product?id=classic-cold-brew` (₹540 / ₹600 MRP) and switch to **Hazelnut Cold Brew** using the same single template (`product.html` + `product.js`).
2. **1:00 – 2:15 | Part B — Knowledge Base & Baseline vs Improved Architecture**:
   - Walk through `kb/kb-001.json`–`kb-018.json` and `baseline.py` (loads full KB, no cache/shortcut).
   - Explain the 3 cost-reduction layers in `backend/assistant.py`: Order-Status Shortcut -> SQLite Cache (`kb_hash`-keyed) -> BM25+Hinglish Top-3 Retrieval.
3. **2:15 – 3:30 | Live Brew Buddy Demo & Safety**:
   - Test `"Where is my order?"` (instant zero-token shortcut), `"Cold brew kitne din chalega?"` (Hinglish), `"Is coffee safe during pregnancy?"` (doctor referral), and repeated query cache hit.
4. **3:30 – 4:30 | Analytics Dashboard & Cost Formula**:
   - Show `/analytics` displaying live SQLite query logs, cache hit rate, token counts, and the Baseline vs Improved comparison table.
5. **4:30 – 5:00 | Automated Testing**:
   - Run `python -m pytest -v` showing all 23 unit/API tests passing.
