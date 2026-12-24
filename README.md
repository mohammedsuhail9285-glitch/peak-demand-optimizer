# VoltGuard — AI Peak-Demand & Energy Tariff Optimizer

VoltGuard is a local-first industrial energy command center built with **FastAPI + LightGBM + scikit-learn** on the backend and **React (Vite) + Tailwind CSS + Apache ECharts** on the frontend. It monitors live plant kVA demand, forecasts 30-minute peak breaches under **Tamil Nadu (TNPDCL) HT-I** industrial tariff rules, audits utility bill PDFs, simulates ToD + battery peak-shaving schedules, and runs an **AI Energy Waste Detective**.

---

## Key Features

### 1. Live Telemetry & 30-Min LightGBM Demand Forecaster
- Streams 1-minute/2-second smart-meter readings over `WS /ws/live` with an on-demand **Simulate Peak Spike** trigger (`POST /api/demo/spike`).
- Predicts demand 30 minutes ahead using a **LightGBM** regressor (`backend/ml/model.pkl`) trained on 30 days of synthetic industrial load (`backend/data/historical_load.csv`).
- Triggers 15-minute cooldown WhatsApp alerts (Twilio when configured in `.env`, simulated log by default) when the 90% sanctioned-demand limit (`450 kVA`) is breached.

### 2. AI Energy Waste Detective (`backend/waste_detective.py`)
- **ML Anomaly Detection (`scikit-learn` `IsolationForest`)**: Scores live and historical consumption patterns (`hour`, `day_of_week`, `kva`, `kw`, `power_factor`) alongside historical hourly median baselines.
- **Deterministic TNPDCL HT-I Cost Estimation (`backend/tariffs.py`)**:
  - **Abnormal Peak Usage**: Detects intervals breaching 90% / 100% sanctioned demand and computes MD ratchet & 2× excess demand penalties.
  - **Poor Power Factor (< 0.90)**: Computes TNPDCL 1.5% energy penalty per `0.01` drop below `0.90` PF.
  - **Unnecessary Off-Shift Consumption**: Flags night (`22:00–05:00`) and Sunday baseload running >15% above historical median.
  - **Peak ToD Surcharge Exposure**: Quantifies `+25%` peak-window (`06:00–10:00`, `18:00–22:00`) surcharge savings opportunities.
- **Severity & SQLite Report History**: Classifies issues (`Low`, `Medium`, `High`, `Critical`), renders ECharts baseline deviation & loss-by-category charts, and persists reports in SQLite (`backend/data/waste_reports.db`) so previous detection reports can be revisited.

### 3. PDF Utility Bill Audit (`backend/bill_parser.py`)
- Extracts Contract Demand, Recorded MD, Total/Peak/Night kWh, and Power Factor from uploaded TNPDCL HT-I PDFs using `PyMuPDF` (`fitz`) + regex (with a built-in sample TNPDCL bill generator).

### 4. AI Shift-Schedule & BESS Peak-Shaving Simulator
- Interactive sliders to model deferrable peak-to-night load shifting (`0–40%`) and Battery Energy Storage System (BESS) peak shaving (`0–300 kWh`), visualizing 24-hour load curves and monthly/annual ₹ savings.

---

## Local Setup & Run Instructions

### Backend (FastAPI + LightGBM)
```powershell
cd d:\voltguard\backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe ml\train.py
.\.venv\Scripts\uvicorn.exe main:app --reload --port 8000
```

### Frontend (React + Vite + ECharts)
```powershell
cd d:\voltguard\frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Running Tests & Production Build

### Backend Tests (`pytest`)
```powershell
cd d:\voltguard\backend
.\.venv\Scripts\pytest.exe -v
```

### Frontend Tests (`vitest`) & Build (`vite`)
```powershell
cd d:\voltguard\frontend
npm test
npm run build
```
