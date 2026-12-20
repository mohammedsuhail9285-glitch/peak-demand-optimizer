# VoltGuard — AI Peak-Demand & Energy Tariff Optimizer

## 1. Overview
VoltGuard is an AI-powered peak-demand forecasting and energy tariff optimization platform. It combines a **FastAPI + LightGBM** backend for time-series load forecasting and tariff/peak-shaving optimization with a **React (Vite) + ECharts** frontend for interactive visualization and scenario analysis.

---

## 2. Architecture
- **Backend (`backend/`)**: Python 3.11+, FastAPI, LightGBM, Pandas/NumPy, Pydantic. Serves load forecasts, peak-demand risk alerts, and optimal dispatch/load-shifting schedules via a REST API.
- **Frontend (`frontend/`)**: React + TypeScript (Vite), Apache ECharts (`echarts` / `echarts-for-react`). Provides an interactive energy dashboard for comparing tariff structures, inspecting forecasted demand curves, and simulating peak-shaving strategies.

---

## 3. Planned Directory Structure
```text
voltguard/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI entrypoint & CORS/router setup
│   │   ├── api/                 # Route handlers (forecast, optimize, tariffs)
│   │   ├── models/              # Pydantic schemas & LightGBM model wrapper
│   │   ├── services/            # Feature engineering, forecasting & optimizer logic
│   │   └── data/                # Sample meter data & tariff definitions
│   ├── tests/                   # Pytest unit & API tests
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/                 # Typed API client for FastAPI endpoints
│   │   ├── components/          # ECharts wrappers, KPI cards, tariff controls
│   │   ├── pages/               # Dashboard & scenario comparison views
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   └── vite.config.ts
├── .gitignore
└── PLAN.md
```

---

## 4. Backend Plan (FastAPI + LightGBM)

### 4.1 Data & Feature Engineering
- Ingest historical interval meter data (e.g., 15-min or hourly kW/kWh) and tariff schedules (Time-of-Use rates, flat vs. tiered rates, monthly peak-demand $/kW charges).
- Generate temporal and lag features: hour of day, day of week, holiday/weekend flags, rolling mean/max demand, and lagged consumption values.

### 4.2 Load & Peak-Demand Forecasting (LightGBM)
- Train LightGBM regression models for point forecasts (expected kW) and quantile forecasts (e.g., P50, P90) to quantify peak-demand risk.
- Persist trained model artifacts and expose inference through a clean service layer.

### 4.3 Tariff & Peak-Shaving Optimizer
- Evaluate baseline energy + demand charges across candidate tariff plans.
- Simulate load shifting and/or battery energy storage (BESS) dispatch constraints (capacity kWh, max charge/discharge kW, round-trip efficiency) to shave peak demand below target thresholds and minimize total bill cost.

### 4.4 API Endpoints
- `GET /health` — Service health check.
- `POST /api/forecast` — Returns hourly/interval load & peak-risk forecast for a requested horizon.
- `POST /api/optimize` — Computes optimal load-shifting / battery dispatch schedule and projected cost savings.
- `GET /api/tariffs` — Lists available tariff structures and TOU rate periods.

---

## 5. Frontend Plan (React + Vite + ECharts)

### 5.1 Dashboard & Controls
- **KPI Summary Cards**: Forecasted Peak Demand (kW), Estimated Monthly Bill, Projected Savings, and Peak-Shaving Reduction (%).
- **Scenario Controls**: Tariff plan selector, target peak cap slider, battery/flexibility parameters, and forecast horizon picker.

### 5.2 ECharts Visualizations
- **Load Forecast & Peak-Shaving Chart**: Multi-series line/area chart comparing baseline demand, LightGBM forecast (with P90 confidence band), optimized load curve, and peak-demand threshold markLine.
- **Tariff TOU Overlay**: Shaded background bands (`markArea`) indicating Off-Peak, Mid-Peak, and On-Peak pricing windows.
- **Cost Breakdown Chart**: Grouped bar chart comparing Energy Charges vs. Peak-Demand Charges before and after optimization.

---

## 6. Milestones
1. **Scaffold & Environment**: Initialize Python `venv` + FastAPI skeleton in `backend/` and Vite React-TS app in `frontend/`.
2. **Forecasting Pipeline**: Build synthetic/sample dataset loader, feature engineering, and LightGBM training/inference module.
3. **Optimization & API**: Implement tariff calculator, peak-shaving optimizer, and FastAPI endpoints with unit tests.
4. **Frontend Dashboard**: Build API client, scenario controls, and interactive ECharts components.
5. **Integration & Verification**: Connect frontend to FastAPI backend, verify end-to-end flows, and validate chart responsiveness.
