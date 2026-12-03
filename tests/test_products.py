"""Automated tests for JSON product loading and validation."""

import json
from pathlib import Path

from backend.main import load_all_products


def test_both_products_loaded_with_exact_assignment_pricing():
    products = load_all_products()
    by_id = {p["id"]: p for p in products}

    assert "classic-cold-brew" in by_id
    assert "hazelnut-cold-brew" in by_id

    classic = by_id["classic-cold-brew"]
    assert classic["name"] == "Daily Brew Classic Cold Brew"
    assert classic["price"] == 540
    assert classic["mrp"] == 600
    assert classic["discount_percent"] == 10
    assert classic["pack_size"] == "200 ml × 6 pack"
    assert len(classic["benefits"]) == 3
    assert len(classic["faqs"]) == 4
    assert len(classic["reviews"]) >= 1
    assert len(classic["images"]) >= 1

    hazelnut = by_id["hazelnut-cold-brew"]
    assert hazelnut["name"] == "Daily Brew Hazelnut Cold Brew"
    assert len(hazelnut["benefits"]) == 3
    assert len(hazelnut["faqs"]) == 4


def test_invalid_or_missing_product_json_handled_safely(tmp_path: Path):
    # Missing directory returns empty list cleanly
    assert load_all_products(tmp_path / "does-not-exist") == []

    # Invalid JSON alongside valid JSON does not crash
    (tmp_path / "broken.json").write_text("{not valid json", encoding="utf-8")
    (tmp_path / "valid.json").write_text(
        json.dumps({"id": "test-brew", "name": "Test Brew", "price": 400, "mrp": 500}),
        encoding="utf-8",
    )
    loaded = load_all_products(tmp_path)
    assert len(loaded) == 1
    assert loaded[0]["id"] == "test-brew"
    assert loaded[0]["discount_percent"] == 20
