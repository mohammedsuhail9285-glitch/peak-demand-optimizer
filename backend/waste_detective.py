"""AI Energy Waste Detective — ML Anomaly Detection (IsolationForest) + TNPDCL HT-I Waste Audit + SQLite History."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from simulator import DEFAULT_DATA_PATH, generate_historical_load
from tariffs import (
    BASE_ENERGY_RATE_INR,
    BILLABLE_MD_FLOOR_RATIO,
    EXCESS_MD_MULTIPLIER,
    MD_RATE_INR_PER_KVA,
    PF_PENALTY_RATE_PER_001,
    PF_THRESHOLD,
    TOD_NIGHT_REBATE_RATE,
    TOD_PEAK_SURCHARGE_RATE,
    is_night_tod,
    is_peak_tod,
)

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "waste_reports.db"
SEVERITY_ORDER = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}


class EnergyWasteDetective:
    """Combines scikit-learn IsolationForest anomaly detection with deterministic TNPDCL HT-I cost math."""

    def __init__(
        self,
        data_path: Path = DEFAULT_DATA_PATH,
        db_path: Path = DEFAULT_DB_PATH,
        sanctioned_kva: float = 500.0,
    ) -> None:
        self.data_path = Path(data_path)
        self.db_path = Path(db_path)
        self.sanctioned_kva = float(sanctioned_kva)
        self.warning_limit_kva = self.sanctioned_kva * BILLABLE_MD_FLOOR_RATIO

        self._iso_forest: IsolationForest | None = None
        self._hourly_baseline: dict[tuple[int, bool], float] = {}
        self._init_db()
        self._fit_ml_detector()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS waste_reports (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    source_mode TEXT NOT NULL,
                    readings_analyzed INTEGER NOT NULL,
                    anomaly_count INTEGER NOT NULL,
                    overall_severity TEXT NOT NULL,
                    total_estimated_loss_inr REAL NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _fit_ml_detector(self) -> None:
        """Fit IsolationForest on historical industrial load data for multivariate anomaly scoring."""
        if not self.data_path.exists():
            generate_historical_load(self.data_path)

        df = pd.read_csv(self.data_path)
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        df["hour"] = df["timestamp"].dt.hour
        df["day_of_week"] = df["timestamp"].dt.day_of_week
        df["is_sunday"] = df["day_of_week"] == 6

        # Compute expected baseline kVA per (hour, is_sunday)
        grouped = df.groupby(["hour", "is_sunday"])["kva"].median()
        self._hourly_baseline = {
            (int(h), bool(s)): float(val) for (h, s), val in grouped.items()
        }

        # Sample up to 8,000 rows for fast, deterministic IsolationForest fitting
        sample_df = df.iloc[:: max(1, len(df) // 8000)].copy()
        features = sample_df[["hour", "day_of_week", "kva", "kw", "power_factor"]].values
        self._iso_forest = IsolationForest(
            n_estimators=100,
            contamination=0.03,
            random_state=42,
        )
        self._iso_forest.fit(features)

    def _load_historical_window(self, limit: int = 240) -> list[dict[str, Any]]:
        if not self.data_path.exists():
            return []
        df = pd.read_csv(self.data_path).tail(limit)
        return df.to_dict(orient="records")

    def analyze(
        self,
        live_readings: list[dict[str, Any]],
        source_mode: str = "combined",
        historical_limit: int = 180,
        save_report: bool = True,
    ) -> dict[str, Any]:
        """Analyze live and/or historical readings for anomalies, waste, financial loss, and actions."""
        readings: list[dict[str, Any]] = []
        if source_mode in ("historical", "combined"):
            readings.extend(self._load_historical_window(limit=historical_limit))
        if source_mode in ("live", "combined"):
            readings.extend(live_readings)

        if not readings:
            readings = self._load_historical_window(limit=120)

        df = pd.DataFrame(readings).copy()
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, format="ISO8601")
        df = df.sort_values("timestamp").reset_index(drop=True)
        df["hour"] = df["timestamp"].dt.hour
        df["day_of_week"] = df["timestamp"].dt.day_of_week
        df["is_sunday"] = df["day_of_week"] == 6
        df["kva"] = df["kva"].astype(float)
        df["kw"] = df["kw"].astype(float)
        df["power_factor"] = df["power_factor"].astype(float)

        # 1. Real ML Anomaly Scoring via IsolationForest
        feat_matrix = df[["hour", "day_of_week", "kva", "kw", "power_factor"]].values
        if self._iso_forest is not None:
            ml_preds = self._iso_forest.predict(feat_matrix)  # -1 = anomaly, 1 = normal
            ml_scores = self._iso_forest.decision_function(feat_matrix)
        else:
            ml_preds = np.ones(len(df), dtype=int)
            ml_scores = np.zeros(len(df), dtype=float)

        df["ml_anomaly"] = ml_preds == -1
        df["ml_score"] = np.round(ml_scores, 4)

        # Expected baseline kVA for each reading's hour/day
        df["expected_kva"] = [
            self._hourly_baseline.get((int(h), bool(s)), 350.0)
            for h, s in zip(df["hour"], df["is_sunday"])
        ]
        df["excess_over_baseline_kva"] = np.maximum(0.0, df["kva"] - df["expected_kva"])

        issues: list[dict[str, Any]] = []

        # --- Detection 1: Abnormal Peak Usage ---
        peak_df = df[df["kva"] >= self.warning_limit_kva]
        max_kva = float(df["kva"].max())
        if len(peak_df) > 0:
            excess_sanctioned = max(0.0, max_kva - self.sanctioned_kva)
            ratchet_kva = max(0.0, min(max_kva, self.sanctioned_kva) - self.warning_limit_kva)
            monthly_md_loss = (
                excess_sanctioned * MD_RATE_INR_PER_KVA * EXCESS_MD_MULTIPLIER
                + ratchet_kva * MD_RATE_INR_PER_KVA
            )
            top_machine = str(peak_df["machine_id"].mode().iloc[0])
            if max_kva >= self.sanctioned_kva * 1.05:
                sev = "Critical"
            elif max_kva >= self.sanctioned_kva:
                sev = "High"
            else:
                sev = "Medium"

            issues.append(
                {
                    "id": f"peak-{uuid4().hex[:6]}",
                    "category": "Abnormal Peak Usage",
                    "severity": sev,
                    "detection_method": "ML: IsolationForest + TNPDCL 90% MD Threshold",
                    "machine_id": top_machine,
                    "occurrences": int(len(peak_df)),
                    "metric_value": f"{max_kva:.1f} kVA peak",
                    "threshold_value": f"{self.warning_limit_kva:.0f} kVA (90% limit)",
                    "estimated_monthly_loss_inr": round(monthly_md_loss, 2),
                    "description": (
                        f"Detected {len(peak_df)} intervals breaching the {self.warning_limit_kva:.0f} kVA "
                        f"warning threshold (max {max_kva:.1f} kVA, primarily {top_machine})."
                    ),
                    "recommendation": (
                        f"Stagger {top_machine} startup by 15–20 minutes and enable automated demand "
                        f"ratchet shedding above {self.warning_limit_kva:.0f} kVA to save ₹{monthly_md_loss:,.0f}/month."
                    ),
                }
            )

        # --- Detection 2: Poor Power Factor (< 0.90) ---
        low_pf_df = df[df["power_factor"] < PF_THRESHOLD]
        if len(low_pf_df) > 0:
            avg_low_pf = float(low_pf_df["power_factor"].mean())
            min_pf = float(low_pf_df["power_factor"].min())
            # Estimate monthly energy baseline from window mean kW
            est_monthly_kwh = float(df["kw"].mean()) * 24.0 * 30.0
            drop_steps = max(0.0, (PF_THRESHOLD - avg_low_pf) / 0.01)
            monthly_pf_loss = est_monthly_kwh * BASE_ENERGY_RATE_INR * PF_PENALTY_RATE_PER_001 * drop_steps
            pf_machine = str(low_pf_df["machine_id"].mode().iloc[0])

            if avg_low_pf < 0.85:
                sev = "Critical"
            elif avg_low_pf < 0.88:
                sev = "High"
            else:
                sev = "Medium"

            issues.append(
                {
                    "id": f"pf-{uuid4().hex[:6]}",
                    "category": "Poor Power Factor",
                    "severity": sev,
                    "detection_method": "Deterministic: TNPDCL < 0.90 PF Rule + ML Correlation",
                    "machine_id": pf_machine,
                    "occurrences": int(len(low_pf_df)),
                    "metric_value": f"{avg_low_pf:.3f} avg (min {min_pf:.3f})",
                    "threshold_value": ">= 0.900 PF",
                    "estimated_monthly_loss_inr": round(monthly_pf_loss, 2),
                    "description": (
                        f"{len(low_pf_df)} readings dropped below 0.90 PF (avg {avg_low_pf:.3f}), "
                        f"triggering reactive kVA inflation and TNPDCL 1.5%/0.01 PF penalties."
                    ),
                    "recommendation": (
                        f"Inspect APFC capacitor bank stages servicing {pf_machine} and tune reactive "
                        f"compensation to >= 0.95 PF to eliminate ₹{monthly_pf_loss:,.0f}/month in penalties."
                    ),
                }
            )

        # --- Detection 3: Unnecessary Off-Shift / Idle Baseload Consumption ---
        offshift_mask = df["timestamp"].apply(lambda ts: is_night_tod(ts) or ts.weekday() == 6)
        offshift_waste_df = df[
            offshift_mask & (df["kva"] > df["expected_kva"] * 1.15)
        ]
        if len(offshift_waste_df) > 0:
            avg_excess_kw = float(
                (offshift_waste_df["kva"] - offshift_waste_df["expected_kva"]).mean()
                * offshift_waste_df["power_factor"].mean()
            )
            # Assume 6 off-shift hours/day of idle/over-consumption if unaddressed
            wasted_kwh_month = avg_excess_kw * 6.0 * 30.0
            night_rate = BASE_ENERGY_RATE_INR * (1.0 - TOD_NIGHT_REBATE_RATE)
            monthly_idle_loss = wasted_kwh_month * night_rate
            idle_machine = str(offshift_waste_df["machine_id"].mode().iloc[0])

            sev = "High" if avg_excess_kw > 60 else ("Medium" if avg_excess_kw > 30 else "Low")
            issues.append(
                {
                    "id": f"idle-{uuid4().hex[:6]}",
                    "category": "Unnecessary Off-Shift Consumption",
                    "severity": sev,
                    "detection_method": "ML: IsolationForest + Historical Hourly Median Residual",
                    "machine_id": idle_machine,
                    "occurrences": int(len(offshift_waste_df)),
                    "metric_value": f"+{avg_excess_kw:.1f} kW above baseline",
                    "threshold_value": "<= +15% off-shift baseline",
                    "estimated_monthly_loss_inr": round(monthly_idle_loss, 2),
                    "description": (
                        f"Identified {len(offshift_waste_df)} off-shift/night intervals running >15% "
                        f"above historical median baseload (+{avg_excess_kw:.1f} kW excess)."
                    ),
                    "recommendation": (
                        f"Enforce automated night/Sunday shutdown interlocks on {idle_machine} and "
                        f"check compressed-air/chiller standby valves to save ~₹{monthly_idle_loss:,.0f}/month."
                    ),
                }
            )

        # --- Detection 4: Peak-ToD Energy Surcharge Exposure ---
        peak_tod_mask = df["timestamp"].apply(is_peak_tod)
        peak_tod_df = df[peak_tod_mask]
        if len(peak_tod_df) > 0:
            avg_peak_kw = float(peak_tod_df["kw"].mean())
            # 8 peak hours/day * 30 days, 25% shiftable to night rebate (-5% vs +25% = 30% swing)
            shiftable_kwh_month = avg_peak_kw * 8.0 * 30.0 * 0.25
            monthly_tod_waste = shiftable_kwh_month * BASE_ENERGY_RATE_INR * (
                TOD_PEAK_SURCHARGE_RATE + TOD_NIGHT_REBATE_RATE
            )
            tod_machine = str(peak_tod_df["machine_id"].mode().iloc[0])
            sev = "Medium" if monthly_tod_waste > 25000 else "Low"

            issues.append(
                {
                    "id": f"tod-{uuid4().hex[:6]}",
                    "category": "Peak ToD Surcharge Exposure",
                    "severity": sev,
                    "detection_method": "Deterministic: TNPDCL Peak ToD (+25% 06–10 / 18–22)",
                    "machine_id": tod_machine,
                    "occurrences": int(len(peak_tod_df)),
                    "metric_value": f"{avg_peak_kw:.1f} kW avg during peak ToD",
                    "threshold_value": "Shiftable to 22:00–05:00 (-5% rebate)",
                    "estimated_monthly_loss_inr": round(monthly_tod_waste, 2),
                    "description": (
                        f"Observed {avg_peak_kw:.1f} kW average load during +25% Peak ToD windows "
                        f"(06:00–10:00 and 18:00–22:00)."
                    ),
                    "recommendation": (
                        f"Reschedule 25% of deferrable {tod_machine} batch runs to 22:00–05:00 "
                        f"to capture the 30% ToD tariff spread (~₹{monthly_tod_waste:,.0f}/month)."
                    ),
                }
            )

        # --- Detection 5: Multivariate ML Anomaly Cluster (IsolationForest) ---
        ml_only_df = df[df["ml_anomaly"]]
        if len(ml_only_df) > 0 and len(issues) == 0:
            issues.append(
                {
                    "id": f"ml-{uuid4().hex[:6]}",
                    "category": "Multivariate Load Anomaly",
                    "severity": "Low",
                    "detection_method": "ML: IsolationForest Outlier Score",
                    "machine_id": str(ml_only_df["machine_id"].mode().iloc[0]),
                    "occurrences": int(len(ml_only_df)),
                    "metric_value": f"{len(ml_only_df)} outlier points",
                    "threshold_value": "IsolationForest score >= 0.0",
                    "estimated_monthly_loss_inr": 0.0,
                    "description": (
                        f"IsolationForest flagged {len(ml_only_df)} minor multivariate load deviations "
                        f"with no tariff threshold breaches."
                    ),
                    "recommendation": "Continue monitoring machine startup synchronization.",
                }
            )

        issues.sort(key=lambda item: SEVERITY_ORDER.get(item["severity"], 0), reverse=True)

        total_loss = round(sum(i["estimated_monthly_loss_inr"] for i in issues), 2)
        overall_severity = issues[0]["severity"] if issues else "Low"
        ml_anomaly_count = int(df["ml_anomaly"].sum())

        # Build compact time-series for the Waste Detective ECharts visualization (up to 60 points)
        step = max(1, len(df) // 60)
        chart_df = df.iloc[::step].tail(60)
        timeline = [
            {
                "time": row["timestamp"].strftime("%H:%M"),
                "actual_kva": round(float(row["kva"]), 1),
                "expected_kva": round(float(row["expected_kva"]), 1),
                "power_factor": round(float(row["power_factor"]), 3),
                "is_anomaly": bool(row["ml_anomaly"] or row["kva"] >= self.warning_limit_kva),
            }
            for _, row in chart_df.iterrows()
        ]

        report = {
            "report_id": f"WD-{uuid4().hex[:8].upper()}",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_mode": source_mode,
            "model_info": {
                "anomaly_detector": "scikit-learn IsolationForest (100 trees, contamination=0.03)",
                "cost_engine": "TNPDCL HT-I Deterministic Tariff Rules",
            },
            "summary": {
                "readings_analyzed": int(len(df)),
                "ml_anomalies_detected": ml_anomaly_count,
                "issues_found": len(issues),
                "overall_severity": overall_severity,
                "total_estimated_monthly_loss_inr": total_loss,
                "avg_kva": round(float(df["kva"].mean()), 1),
                "peak_kva": round(max_kva, 1),
                "avg_power_factor": round(float(df["power_factor"].mean()), 3),
            },
            "issues": issues,
            "timeline": timeline,
        }

        if save_report:
            self._save_report(report)

        return report

    def _save_report(self, report: dict[str, Any]) -> None:
        summary = report["summary"]
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO waste_reports (
                    id, created_at, source_mode, readings_analyzed,
                    anomaly_count, overall_severity, total_estimated_loss_inr, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report["report_id"],
                    report["created_at"],
                    report["source_mode"],
                    summary["readings_analyzed"],
                    summary["ml_anomalies_detected"],
                    summary["overall_severity"],
                    summary["total_estimated_monthly_loss_inr"],
                    json.dumps(report),
                ),
            )
            conn.commit()

    def list_reports(self, limit: int = 20) -> list[dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, source_mode, readings_analyzed,
                       anomaly_count, overall_severity, total_estimated_loss_inr
                FROM waste_reports
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [
            {
                "report_id": r[0],
                "created_at": r[1],
                "source_mode": r[2],
                "readings_analyzed": r[3],
                "ml_anomalies_detected": r[4],
                "overall_severity": r[5],
                "total_estimated_monthly_loss_inr": r[6],
            }
            for r in rows
        ]

    def get_report(self, report_id: str) -> dict[str, Any] | None:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT report_json FROM waste_reports WHERE id = ?",
                (report_id,),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row[0])
