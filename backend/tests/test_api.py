"""Automated tests for VoltGuard tariff engine and FastAPI endpoints."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app  # noqa: E402
from tariffs import (  # noqa: E402
    calculate_monthly_audit,
    estimate_breach_penalty,
    is_peak_tod,
)
from waste_detective import EnergyWasteDetective  # noqa: E402


def test_is_peak_tod() -> None:
    assert is_peak_tod(datetime(2026, 12, 20, 7, 30, tzinfo=timezone.utc)) is True
    assert is_peak_tod(datetime(2026, 12, 20, 19, 0, tzinfo=timezone.utc)) is True
    assert is_peak_tod(datetime(2026, 12, 20, 13, 0, tzinfo=timezone.utc)) is False
    assert is_peak_tod(datetime(2026, 12, 20, 23, 0, tzinfo=timezone.utc)) is False


def test_calculate_monthly_audit_math() -> None:
    audit = calculate_monthly_audit(
        contract_kva=500.0,
        recorded_md_kva=520.0,
        total_kwh=100000.0,
        peak_kwh=20000.0,
        power_factor=0.88,
        night_kwh=10000.0,
    )
    charges = audit["charges_inr"]

    # Base energy: 100,000 * 7.50 = 750,000
    assert charges["base_energy_charge"] == 750000.0
    # ToD peak surcharge: 20,000 * 7.50 * 0.25 = 37,500
    assert charges["tod_peak_surcharge"] == 37500.0
    # ToD night rebate: 10,000 * 7.50 * 0.05 = 3,750
    assert charges["tod_night_rebate"] == 3750.0
    # Base MD: 520 * 608 = 316,160
    assert charges["base_md_charge"] == 316160.0
    # Excess MD penalty: 20 * 608 * 2 = 24,320
    assert charges["excess_md_penalty"] == 24320.0
    # PF penalty: 0.02 drop => 2 * 1.5% = 3% of 750,000 = 22,500
    assert charges["pf_penalty"] == 22500.0
    assert charges["avoidable_waste"] == 24320.0 + 37500.0 + 22500.0


def test_estimate_breach_penalty() -> None:
    normal = estimate_breach_penalty(400.0, 500.0)
    assert normal["risk_level"] == "NORMAL"
    assert normal["excess_penalty_inr"] == 0.0

    warning = estimate_breach_penalty(470.0, 500.0)
    assert warning["risk_level"] == "WARNING"

    critical = estimate_breach_penalty(525.0, 500.0)
    assert critical["risk_level"] == "CRITICAL"
    assert critical["excess_kva"] == 25.0
    assert critical["excess_penalty_inr"] == 25.0 * 608.0 * 2.0


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["model_loaded"] is True


def test_ingest_endpoint() -> None:
    with TestClient(app) as client:
        resp = client.post(
            "/api/ingest",
            json={
                "kw": 455.0,
                "kva": 520.0,
                "power_factor": 0.875,
                "machine_id": "COMPRESSOR_02",
                "spike_active": True,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["predicted_kva_30m"] >= 450.0
        assert body["risk_level"] in ("WARNING", "CRITICAL")


def test_demo_spike_endpoint() -> None:
    with TestClient(app) as client:
        resp = client.post("/api/demo/spike")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "spike_triggered"
        assert body["current_kva"] > 350.0


def test_parse_bill_sample_endpoint() -> None:
    with TestClient(app) as client:
        resp = client.post("/api/parse-bill?use_sample=true")
        assert resp.status_code == 200
        body = resp.json()
        assert body["charges_inr"]["total_bill"] > 0
        assert body["charges_inr"]["avoidable_waste"] > 0
        assert len(body["recommendations"]) > 0


def test_optimize_schedule_endpoint() -> None:
    with TestClient(app) as client:
        resp = client.post(
            "/api/optimize-schedule",
            json={"shiftable_pct": 20.0, "battery_kwh": 120.0, "battery_kw": 70.0},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["hours"]) == 24
        assert body["optimized_summary"]["peak_md_kva"] < body["baseline_summary"]["peak_md_kva"]
        assert body["savings"]["monthly_savings_inr"] > 0


def test_waste_detective_unit_and_sqlite(tmp_path: Path) -> None:
    db_file = tmp_path / "test_waste.db"
    detective = EnergyWasteDetective(db_path=db_file, sanctioned_kva=500.0)

    # Inject abnormal peak + poor PF + off-shift excess readings
    synthetic_live = [
        {
            "timestamp": "2026-12-20T01:15:00+00:00",  # Night / Sunday off-shift
            "kw": 440.0,
            "kva": 525.0,
            "power_factor": 0.838,
            "machine_id": "COMPRESSOR_02",
        },
        {
            "timestamp": "2026-12-20T01:16:00+00:00",
            "kw": 430.0,
            "kva": 512.0,
            "power_factor": 0.840,
            "machine_id": "COMPRESSOR_02",
        },
    ]
    report = detective.analyze(live_readings=synthetic_live, source_mode="live")
    categories = {issue["category"] for issue in report["issues"]}
    assert "Abnormal Peak Usage" in categories
    assert "Poor Power Factor" in categories
    assert "Unnecessary Off-Shift Consumption" in categories
    assert report["summary"]["overall_severity"] in ("High", "Critical")
    assert report["summary"]["total_estimated_monthly_loss_inr"] > 0

    history = detective.list_reports(limit=5)
    assert len(history) == 1
    assert history[0]["report_id"] == report["report_id"]

    loaded = detective.get_report(report["report_id"])
    assert loaded is not None
    assert loaded["report_id"] == report["report_id"]


def test_waste_detective_endpoints() -> None:
    with TestClient(app) as client:
        analyze_resp = client.post("/api/waste-detective/analyze?source=combined")
        assert analyze_resp.status_code == 200
        report = analyze_resp.json()
        assert report["report_id"].startswith("WD-")
        assert report["summary"]["readings_analyzed"] > 0

        list_resp = client.get("/api/waste-detective/reports")
        assert list_resp.status_code == 200
        reports = list_resp.json()
        assert any(r["report_id"] == report["report_id"] for r in reports)

        get_resp = client.get(f"/api/waste-detective/reports/{report['report_id']}")
        assert get_resp.status_code == 200
        assert get_resp.json()["report_id"] == report["report_id"]

        missing_resp = client.get("/api/waste-detective/reports/WD-DOESNOTEXIST")
        assert missing_resp.status_code == 404
