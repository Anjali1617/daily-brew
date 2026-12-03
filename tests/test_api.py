"""End-to-end FastAPI TestClient tests for pages and REST/AI endpoints."""

from fastapi.testclient import TestClient

from backend import assistant, database
from backend.main import app


client = TestClient(app)


def test_health_and_frontend_pages():
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    for route in ("/", "/products", "/product", "/brew-buddy", "/analytics"):
        resp = client.get(route)
        assert resp.status_code == 200
        assert "DAILY BREW" in resp.text


def test_products_endpoints():
    resp = client.get("/api/products")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 2

    classic = client.get("/api/products/classic-cold-brew")
    assert classic.status_code == 200
    assert classic.json()["product"]["price"] == 540
    assert classic.json()["product"]["mrp"] == 600

    missing = client.get("/api/products/non-existent-item")
    assert missing.status_code == 404


def test_offers_endpoint():
    resp = client.get("/api/offers?check_date=2026-06-15")
    assert resp.status_code == 200
    assert resp.json()["active_offer"]["coupon_code"] == "BREW15"

    bad = client.get("/api/offers?check_date=invalid")
    assert bad.status_code == 400


def test_chat_validation_and_analytics_flow(monkeypatch, tmp_path):
    temp_db = tmp_path / "api_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(temp_db))
    database.init_db()

    empty_resp = client.post("/api/chat", json={"question": "   "})
    assert empty_resp.status_code == 400

    long_resp = client.post("/api/chat", json={"question": "x" * 505})
    assert long_resp.status_code == 400

    # Order shortcut works cleanly with zero LLM calls
    order_resp = client.post("/api/chat", json={"question": "Where is my order?"})
    assert order_resp.status_code == 200
    payload = order_resp.json()
    assert payload["shortcut_used"] is True
    assert "order number" in payload["answer"].lower()

    # Analytics reflects the recorded query
    analytics_resp = client.get("/api/analytics")
    assert analytics_resp.status_code == 200
    analytics = analytics_resp.json()["analytics"]
    assert analytics["has_data"] is True
    assert analytics["total_questions"] >= 1
    assert analytics["order_shortcuts"] >= 1

    # Mocked LLM chat works in improved mode
    monkeypatch.setattr(assistant, "call_llm", lambda s, u: ("Mix 1 part coarse coffee with 8 parts cold water.", 110, 14))
    chat_resp = client.post("/api/chat", json={"question": "How do I make cold brew at home?"})
    assert chat_resp.status_code == 200
    assert chat_resp.json()["input_tokens"] == 110

    eval_resp = client.get("/api/evaluation/results")
    assert eval_resp.status_code == 200
