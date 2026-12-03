"""FastAPI backend serving Daily Brew frontend pages and JSON/AI APIs."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.analytics import get_analytics_summary, load_saved_evaluation
from backend.assistant import MAX_QUESTION_LENGTH, answer_baseline_mode, answer_improved
from backend.database import init_db
from backend.evaluation import run_full_evaluation
from backend.llm_provider import get_provider_config

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_PRODUCTS_DIR = _PROJECT_ROOT / "data" / "products"
_OFFERS_PATH = _PROJECT_ROOT / "data" / "offers.json"
_FRONTEND_DIR = _PROJECT_ROOT / "frontend"
_STATIC_DIR = _FRONTEND_DIR / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="DAILY BREW API",
    description="AI-powered specialty coffee e-commerce and Brew Buddy support platform.",
    version="1.0.0",
    lifespan=lifespan,
)

if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    question: str = Field(..., description="Customer question for Brew Buddy")
    mode: Literal["improved", "baseline"] = Field(
        default="improved",
        description="Assistant mode: improved (default) or baseline for testing comparison",
    )


def _parse_iso_date(value: Any) -> Optional[date]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def load_all_products(products_dir: Optional[Path] = None) -> list[dict[str, Any]]:
    """Load product JSON files safely, skipping invalid/corrupted files without crashing."""
    directory = products_dir or _PRODUCTS_DIR
    if not directory.exists():
        return []

    products: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(raw, dict):
            continue
        if not raw.get("id") or not raw.get("name"):
            continue
        price = raw.get("price")
        mrp = raw.get("mrp")
        if isinstance(price, (int, float)) and isinstance(mrp, (int, float)) and mrp > 0:
            raw["discount_percent"] = round(((mrp - price) / mrp) * 100)
        else:
            raw["discount_percent"] = 0
        products.append(raw)
    return products


def evaluate_offers(offers_path: Optional[Path] = None, today: Optional[date] = None) -> dict[str, Any]:
    """Load offers JSON and filter strictly by enabled flag and valid start/end dates."""
    path = offers_path or _OFFERS_PATH
    ref_date = today or date.today()
    if not path.exists():
        return {"active_offer": None, "offers": [], "reference_date": ref_date.isoformat()}

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {
            "active_offer": None,
            "offers": [],
            "reference_date": ref_date.isoformat(),
            "error": "Invalid offers configuration.",
        }

    raw_offers = payload.get("offers") if isinstance(payload, dict) else None
    if not isinstance(raw_offers, list):
        return {"active_offer": None, "offers": [], "reference_date": ref_date.isoformat()}

    evaluated: list[dict[str, Any]] = []
    active_offer: Optional[dict[str, Any]] = None

    for item in raw_offers:
        if not isinstance(item, dict):
            continue
        enabled = bool(item.get("enabled", False))
        start_d = _parse_iso_date(item.get("start_date"))
        end_d = _parse_iso_date(item.get("end_date"))

        if start_d is None or end_d is None or end_d < start_d:
            status = "invalid_dates"
            is_visible = False
        elif not enabled:
            status = "disabled"
            is_visible = False
        elif ref_date < start_d:
            status = "upcoming"
            is_visible = False
        elif ref_date > end_d:
            status = "expired"
            is_visible = False
        else:
            status = "active"
            is_visible = True

        enriched = {
            **item,
            "status": status,
            "is_visible": is_visible,
        }
        evaluated.append(enriched)
        if is_visible and active_offer is None:
            active_offer = enriched

    return {
        "active_offer": active_offer,
        "offers": evaluated,
        "reference_date": ref_date.isoformat(),
    }


# ---------------------------------------------------------------------------
# API Routes
# ---------------------------------------------------------------------------


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    cfg = get_provider_config()
    return {
        "status": "ok",
        "service": "daily-brew",
        "provider": cfg.provider,
        "model": cfg.model,
        "api_key_configured": bool(cfg.api_key),
    }


@app.get("/api/products")
def api_products() -> dict[str, Any]:
    products = load_all_products()
    return {"products": products, "count": len(products)}


@app.get("/api/products/{product_id}")
def api_product_detail(product_id: str) -> dict[str, Any]:
    products = load_all_products()
    for prod in products:
        if prod.get("id") == product_id or prod.get("slug") == product_id:
            return {"product": prod}
    raise HTTPException(status_code=404, detail="Product not found.")


@app.get("/api/offers")
def api_offers(check_date: Optional[str] = Query(default=None, description="Optional YYYY-MM-DD test date")) -> dict[str, Any]:
    parsed_date: Optional[date] = None
    if check_date is not None:
        parsed_date = _parse_iso_date(check_date)
        if parsed_date is None:
            raise HTTPException(status_code=400, detail="Invalid check_date format. Use YYYY-MM-DD.")
    return evaluate_offers(today=parsed_date)


@app.post("/api/chat")
def api_chat(req: ChatRequest) -> JSONResponse:
    question = (req.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Please enter a question before sending.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Question is too long. Maximum {MAX_QUESTION_LENGTH} characters allowed.",
        )

    try:
        if req.mode == "baseline":
            result = answer_baseline_mode(question)
        else:
            result = answer_improved(question)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "question": question,
                "answer": "Brew Buddy is temporarily unavailable. Please try again in a moment.",
                "mode": req.mode,
                "error": "internal_error",
            },
        )

    status_code = 200
    if result.get("error") in ("rate_limit",):
        status_code = 429
    elif result.get("error") in ("missing_api_key", "invalid_api_key", "timeout", "network_error", "empty_response"):
        status_code = 503
    elif result.get("error"):
        status_code = 502

    return JSONResponse(status_code=status_code, content=result)


@app.get("/api/analytics")
def api_analytics() -> dict[str, Any]:
    summary = get_analytics_summary()
    evaluation = load_saved_evaluation()
    return {
        "analytics": summary,
        "evaluation": evaluation,
    }


@app.get("/api/evaluation/results")
def api_evaluation_results() -> dict[str, Any]:
    return load_saved_evaluation()


@app.post("/api/evaluation/run")
def api_evaluation_run() -> dict[str, Any]:
    cfg = get_provider_config()
    if not cfg.api_key:
        raise HTTPException(
            status_code=400,
            detail="Cannot run evaluation: configure GEMINI_API_KEY or GROQ_API_KEY in .env first.",
        )
    return run_full_evaluation(log_to_app_db=False)


# ---------------------------------------------------------------------------
# Frontend Page Routes
# ---------------------------------------------------------------------------


def _serve_page(filename: str) -> FileResponse:
    path = _FRONTEND_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Page not found.")
    return FileResponse(str(path))


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="8" fill="#17352a"/>'
        '<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
        'font-family="Georgia,serif" font-size="30" font-weight="bold" fill="#f7f3ec">DB</text>'
        '</svg>'
    )
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/")
def page_home() -> FileResponse:
    return _serve_page("index.html")


@app.get("/products")
def page_products() -> FileResponse:
    return _serve_page("products.html")


@app.get("/product")
def page_product_details() -> FileResponse:
    return _serve_page("product.html")


@app.get("/brew-buddy")
def page_brew_buddy() -> FileResponse:
    return _serve_page("brew-buddy.html")


@app.get("/analytics")
def page_analytics() -> FileResponse:
    return _serve_page("analytics.html")
