"""Automated tests for JSON promotional offer date & enablement rules."""

import json
from datetime import date
from pathlib import Path

from backend.main import evaluate_offers


def _write_offers(tmp_path: Path, offers: list[dict]) -> Path:
    p = tmp_path / "offers.json"
    p.write_text(json.dumps({"offers": offers}), encoding="utf-8")
    return p


def test_default_offers_file_active_offer():
    result = evaluate_offers(today=date(2026, 6, 15))
    assert result["active_offer"] is not None
    assert result["active_offer"]["coupon_code"] == "BREW15"
    assert result["active_offer"]["is_visible"] is True


def test_offer_states_active_upcoming_expired_disabled_invalid(tmp_path: Path):
    base = {
        "id": "o1",
        "title": "FLAT 15% OFF",
        "description": "Test offer",
        "discount_percent": 15,
        "coupon_code": "BREW15",
        "start_date": "2026-05-01",
        "end_date": "2026-05-31",
        "enabled": True,
    }

    # Active
    p = _write_offers(tmp_path, [base])
    res_active = evaluate_offers(p, today=date(2026, 5, 15))
    assert res_active["active_offer"] is not None
    assert res_active["offers"][0]["status"] == "active"

    # Boundary start & end dates are active
    assert evaluate_offers(p, today=date(2026, 5, 1))["active_offer"] is not None
    assert evaluate_offers(p, today=date(2026, 5, 31))["active_offer"] is not None

    # Upcoming
    res_upcoming = evaluate_offers(p, today=date(2026, 4, 20))
    assert res_upcoming["active_offer"] is None
    assert res_upcoming["offers"][0]["status"] == "upcoming"

    # Expired
    res_expired = evaluate_offers(p, today=date(2026, 6, 1))
    assert res_expired["active_offer"] is None
    assert res_expired["offers"][0]["status"] == "expired"

    # Disabled
    p_disabled = _write_offers(tmp_path, [{**base, "enabled": False}])
    res_disabled = evaluate_offers(p_disabled, today=date(2026, 5, 15))
    assert res_disabled["active_offer"] is None
    assert res_disabled["offers"][0]["status"] == "disabled"

    # Invalid date string
    p_bad_date = _write_offers(tmp_path, [{**base, "start_date": "not-a-date"}])
    res_bad = evaluate_offers(p_bad_date, today=date(2026, 5, 15))
    assert res_bad["active_offer"] is None
    assert res_bad["offers"][0]["status"] == "invalid_dates"

    # End before start
    p_reversed = _write_offers(tmp_path, [{**base, "start_date": "2026-06-10", "end_date": "2026-06-01"}])
    res_rev = evaluate_offers(p_reversed, today=date(2026, 6, 5))
    assert res_rev["active_offer"] is None
    assert res_rev["offers"][0]["status"] == "invalid_dates"
