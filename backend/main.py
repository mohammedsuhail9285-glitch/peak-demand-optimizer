"""VoltGuard FastAPI Server — Real-time Telemetry, LightGBM Forecasting, WebSockets & Bill Audit."""

from __future__ import annotations

import asyncio
import os
import pickle
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from alerts import AlertManager
from bill_parser import generate_sample_tnpdcl_pdf_bytes, parse_bill_pdf
from simulator import LiveMeterSimulator
from tariffs import estimate_breach_penalty, is_peak_tod, simulate_load_optimization
from waste_detective import EnergyWasteDetective

load_dotenv()

SANCTIONED_KVA = float(os.getenv("PLANT_SANCTIONED_KVA", "500"))
BREACH_THRESHOLD_PCT = float(os.getenv("BREACH_THRESHOLD_PCT", "0.90"))
WARNING_LIMIT_KVA = SANCTIONED_KVA * BREACH_THRESHOLD_PCT
MODEL_PATH = Path(__file__).resolve().parent / "ml" / "model.pkl"
FEATURE_COLUMNS = [
    "hour",
    "day_of_week",
    "is_peak_tod",
    "kva_lag_15m",
    "kva_lag_30m",
    "rolling_mean_15m",
]


class MeterReadingIn(BaseModel):
    timestamp: str | None = None
    kw: float = Field(..., ge=0)
    kva: float = Field(..., ge=0)
    power_factor: float = Field(0.92, ge=0.0, le=1.0)
    machine_id: str = "COMPRESSOR_02"
    spike_active: bool = False


class ScheduleOptimizeIn(BaseModel):
    shiftable_pct: float = Field(15.0, ge=0.0, le=45.0)
    battery_kwh: float = Field(100.0, ge=0.0, le=500.0)
    battery_kw: float = Field(60.0, ge=0.0, le=250.0)


class PlantState:
    """Holds in-memory sliding window, LightGBM model, simulator, alerts, and WS clients."""

    def __init__(self) -> None:
        self.sanctioned_kva = SANCTIONED_KVA
        self.warning_limit_kva = WARNING_LIMIT_KVA
        self.simulator = LiveMeterSimulator(sanctioned_kva=self.sanctioned_kva)
        self.alerts = AlertManager(cooldown_minutes=15)
        self.waste_detective = EnergyWasteDetective(sanctioned_kva=self.sanctioned_kva)
        self.window: deque[dict[str, Any]] = deque(maxlen=60)
        self.ws_clients: set[WebSocket] = set()
        self.model: Any = None
        self.model_loaded = False
        self._load_model()
        self._seed_window()

    def _load_model(self) -> None:
        if MODEL_PATH.exists():
            with open(MODEL_PATH, "rb") as f:
                payload = pickle.load(f)
            self.model = payload["model"]
            self.model_loaded = True

    def _seed_window(self) -> None:
        for _ in range(30):
            self.window.append(self.simulator.next_reading())

    def _predict_30m_kva(self, reading: dict[str, Any]) -> float:
        kva_values = [r["kva"] for r in self.window]
        rolling_15m = sum(kva_values[-15:]) / max(1, len(kva_values[-15:]))
        lag_15m = kva_values[-15] if len(kva_values) >= 15 else kva_values[0]
        lag_30m = kva_values[-30] if len(kva_values) >= 30 else kva_values[0]

        ts = datetime.fromisoformat(reading["timestamp"].replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)

        if self.model is not None:
            X = pd.DataFrame(
                [
                    {
                        "hour": ts.hour,
                        "day_of_week": ts.weekday(),
                        "is_peak_tod": 1 if is_peak_tod(ts) else 0,
                        "kva_lag_15m": lag_15m,
                        "kva_lag_30m": lag_30m,
                        "rolling_mean_15m": rolling_15m,
                    }
                ],
                columns=FEATURE_COLUMNS,
            )
            lgb_pred = float(self.model.predict(X)[0])
        else:
            lgb_pred = rolling_15m

        current_kva = float(reading["kva"])
        # Capture rapid upward surges immediately so 15-min compressor spikes trigger breach warnings
        if reading.get("spike_active") or current_kva > rolling_15m + 35.0:
            return round(max(lgb_pred, current_kva * 0.97), 2)
        return round(lgb_pred, 2)

    def process_reading(self, reading: dict[str, Any]) -> dict[str, Any]:
        """Append reading to sliding window, run LightGBM forecast, evaluate breach & alerts."""
        if not reading.get("timestamp"):
            reading["timestamp"] = datetime.now(timezone.utc).isoformat()

        self.window.append(reading)
        recent_15 = [r["kva"] for r in list(self.window)[-15:]]
        rolling_mean_15m = round(sum(recent_15) / max(1, len(recent_15)), 2)

        predicted_kva = self._predict_30m_kva(reading)
        breach = estimate_breach_penalty(predicted_kva, self.sanctioned_kva)
        risk_level = breach["risk_level"]

        triggered_alert = None
        if predicted_kva >= self.warning_limit_kva:
            alert_type = "CRITICAL_BREACH" if risk_level == "CRITICAL" else "WARNING_BREACH"
            triggered_alert = self.alerts.maybe_trigger_alert(
                alert_type=alert_type,
                predicted_kva=predicted_kva,
                sanctioned_kva=self.sanctioned_kva,
                machine_id=reading.get("machine_id", "COMPRESSOR_02"),
                penalty_inr=max(breach["estimated_penalty_inr"], 15200.0),
            )

        return {
            "reading": reading,
            "rolling_mean_15m": rolling_mean_15m,
            "predicted_kva_30m": predicted_kva,
            "sanctioned_kva": self.sanctioned_kva,
            "warning_limit_kva": self.warning_limit_kva,
            "risk_level": risk_level,
            "estimated_penalty_inr": breach["estimated_penalty_inr"],
            "total_penalty_avoided_inr": self.alerts.total_penalty_avoided_inr(),
            "triggered_alert": triggered_alert,
            "alerts": self.alerts.get_alerts(limit=25),
        }

    async def broadcast(self, payload: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in list(self.ws_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.ws_clients.discard(ws)


state = PlantState()


async def _simulator_loop() -> None:
    """Background task generating live smart-meter telemetry every 2 seconds."""
    while True:
        await asyncio.sleep(2.0)
        if not state.ws_clients:
            continue
        reading = state.simulator.next_reading()
        payload = state.process_reading(reading)
        await state.broadcast(payload)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_simulator_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="VoltGuard API",
    description="AI Peak-Demand & TNPDCL HT-I Energy Tariff Optimizer",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, Any]:
    return {"status": "ok", "model_loaded": state.model_loaded}


@app.get("/api/state")
def get_state() -> dict[str, Any]:
    recent = list(state.window)[-30:]
    latest = recent[-1] if recent else state.simulator.next_reading()
    rolling_15 = [r["kva"] for r in recent[-15:]]
    rolling_mean_15m = round(sum(rolling_15) / max(1, len(rolling_15)), 2)
    predicted_kva = state._predict_30m_kva(latest)
    breach = estimate_breach_penalty(predicted_kva, state.sanctioned_kva)

    return {
        "plant": {
            "sanctioned_kva": state.sanctioned_kva,
            "warning_limit_kva": state.warning_limit_kva,
            "tariff_category": "TNPDCL HT-I Industrial",
        },
        "latest": latest,
        "rolling_mean_15m": rolling_mean_15m,
        "predicted_kva_30m": predicted_kva,
        "risk_level": breach["risk_level"],
        "total_penalty_avoided_inr": state.alerts.total_penalty_avoided_inr(),
        "recent_readings": recent,
        "alerts": state.alerts.get_alerts(limit=25),
    }


@app.post("/api/ingest")
async def ingest_reading(payload: MeterReadingIn) -> dict[str, Any]:
    reading = payload.model_dump()
    result = state.process_reading(reading)
    await state.broadcast(result)
    return result


@app.post("/api/demo/spike")
async def trigger_demo_spike() -> dict[str, Any]:
    spike_info = state.simulator.trigger_spike(surge_kva=135.0, ticks=18)
    reading = state.simulator.next_reading()
    processed = state.process_reading(reading)
    await state.broadcast(processed)
    return {
        **spike_info,
        "current_kva": processed["reading"]["kva"],
        "predicted_kva_30m": processed["predicted_kva_30m"],
        "risk_level": processed["risk_level"],
        "triggered_alert": processed["triggered_alert"],
    }


@app.post("/api/parse-bill")
async def parse_bill_endpoint(
    use_sample: bool = Query(False),
    file: UploadFile | None = File(None),
) -> dict[str, Any]:
    if use_sample:
        pdf_bytes = generate_sample_tnpdcl_pdf_bytes()
        return parse_bill_pdf(pdf_bytes)

    if file is None:
        raise HTTPException(
            status_code=400,
            detail="Upload a PDF file or pass ?use_sample=true to audit the sample TNPDCL bill.",
        )

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    return parse_bill_pdf(pdf_bytes)


@app.post("/api/optimize-schedule")
def optimize_schedule(payload: ScheduleOptimizeIn) -> dict[str, Any]:
    return simulate_load_optimization(
        sanctioned_kva=state.sanctioned_kva,
        shiftable_pct=payload.shiftable_pct,
        battery_kwh=payload.battery_kwh,
        battery_kw=payload.battery_kw,
    )


@app.post("/api/waste-detective/analyze")
def analyze_energy_waste(
    source: str = Query("combined", pattern="^(live|historical|combined)$"),
) -> dict[str, Any]:
    return state.waste_detective.analyze(
        live_readings=list(state.window),
        source_mode=source,
    )


@app.get("/api/waste-detective/reports")
def list_waste_reports(limit: int = Query(20, ge=1, le=100)) -> list[dict[str, Any]]:
    return state.waste_detective.list_reports(limit=limit)


@app.get("/api/waste-detective/reports/{report_id}")
def get_waste_report(report_id: str) -> dict[str, Any]:
    report = state.waste_detective.get_report(report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Waste detection report not found.")
    return report


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket) -> None:
    await websocket.accept()
    state.ws_clients.add(websocket)
    try:
        # Send immediate snapshot on connect
        reading = state.simulator.next_reading()
        await websocket.send_json(state.process_reading(reading))
        while True:
            # Keep connection open; client can also send "ping"
            await websocket.receive_text()
    except WebSocketDisconnect:
        state.ws_clients.discard(websocket)
    except Exception:
        state.ws_clients.discard(websocket)
