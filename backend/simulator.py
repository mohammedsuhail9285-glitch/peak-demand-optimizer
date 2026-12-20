"""Industrial smart-meter data generator and live telemetry simulator."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

DEFAULT_DATA_PATH = Path(__file__).resolve().parent / "data" / "historical_load.csv"
MACHINES = ["RING_FRAME_01", "COMPRESSOR_02", "CARDING_03", "CHILLER_04"]


def _base_shift_kva(hour: int, day_of_week: int) -> float:
    """Return realistic spinning-mill / MSME base load in kVA for a given hour and weekday."""
    is_sunday = day_of_week == 6
    if is_sunday:
        # Reduced Sunday maintenance / standby load
        return 210.0 + 35.0 * math.sin((hour / 24.0) * 2 * math.pi)

    if 6 <= hour < 14:
        # Morning shift (peak production)
        return 375.0 + 30.0 * math.sin(((hour - 6) / 8.0) * math.pi)
    if 14 <= hour < 22:
        # Afternoon / evening shift
        return 360.0 + 25.0 * math.sin(((hour - 14) / 8.0) * math.pi)
    # Night shift (22:00 - 06:00)
    return 295.0 + 15.0 * math.cos((hour / 6.0) * math.pi)


def generate_historical_load(
    output_path: Path | str = DEFAULT_DATA_PATH,
    days: int = 30,
    seed: int = 42,
) -> Path:
    """Generate `days` of 1-minute industrial load data and save to CSV."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed)
    total_minutes = days * 24 * 60
    end_dt = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    start_dt = end_dt - timedelta(minutes=total_minutes - 1)

    timestamps = [start_dt + timedelta(minutes=i) for i in range(total_minutes)]

    # Pre-schedule occasional 15-minute compressor/motor spikes (~2 per day)
    spike_mask = np.zeros(total_minutes, dtype=float)
    num_spikes = days * 2
    spike_starts = rng.integers(30, total_minutes - 30, size=num_spikes)
    for start_idx in spike_starts:
        surge = float(rng.uniform(85.0, 145.0))
        spike_mask[start_idx : start_idx + 15] += surge

    records: list[dict[str, Any]] = []
    prev_noise = 0.0
    for idx, ts in enumerate(timestamps):
        base = _base_shift_kva(ts.hour, ts.weekday())
        # Autocorrelated noise for smooth 1-minute transitions
        prev_noise = 0.85 * prev_noise + float(rng.normal(0.0, 7.5))
        kva = max(140.0, base + prev_noise + spike_mask[idx])

        # Power factor dips slightly during heavy inductive motor spikes
        pf_dip = 0.04 if spike_mask[idx] > 0 else 0.0
        pf = float(np.clip(0.93 - pf_dip + rng.normal(0.0, 0.012), 0.78, 0.99))
        kw = kva * pf

        machine_id = "COMPRESSOR_02" if spike_mask[idx] > 0 else MACHINES[idx % len(MACHINES)]
        records.append(
            {
                "timestamp": ts.isoformat(),
                "kw": round(kw, 2),
                "kva": round(kva, 2),
                "power_factor": round(pf, 4),
                "machine_id": machine_id,
            }
        )

    df = pd.DataFrame(records)
    df.to_csv(output_path, index=False)
    return output_path


class LiveMeterSimulator:
    """Streams realistic 1-minute/live smart-meter readings with on-demand spike injection."""

    def __init__(self, sanctioned_kva: float = 500.0, seed: int = 123) -> None:
        self.sanctioned_kva = sanctioned_kva
        self._rng = np.random.default_rng(seed)
        self._prev_noise = 0.0
        self._spike_ticks_remaining = 0
        self._spike_surge_kva = 0.0
        self._tick = 0

    def trigger_spike(self, surge_kva: float = 125.0, ticks: int = 18) -> dict[str, Any]:
        """Inject a high-load surge for `ticks` readings to test breach alerts."""
        self._spike_surge_kva = float(surge_kva)
        self._spike_ticks_remaining = int(ticks)
        return {
            "status": "spike_triggered",
            "surge_kva": self._spike_surge_kva,
            "duration_ticks": self._spike_ticks_remaining,
        }

    def next_reading(self, now: datetime | None = None) -> dict[str, Any]:
        """Generate the next smart-meter reading."""
        ts = now or datetime.now(timezone.utc)
        base = _base_shift_kva(ts.hour, ts.weekday())
        self._prev_noise = 0.80 * self._prev_noise + float(self._rng.normal(0.0, 6.0))

        spike_active = self._spike_ticks_remaining > 0
        surge = 0.0
        if spike_active:
            surge = self._spike_surge_kva + float(self._rng.normal(0.0, 8.0))
            self._spike_ticks_remaining -= 1

        kva = max(150.0, base + self._prev_noise + surge)
        if spike_active:
            # Ensure demo spike reliably tests breach thresholds even during low-load Sunday/night shifts
            kva = max(kva, self.sanctioned_kva * 0.96 + float(self._rng.uniform(10.0, 35.0)))
        pf_base = 0.87 if spike_active else 0.93
        pf = float(np.clip(pf_base + self._rng.normal(0.0, 0.01), 0.78, 0.99))
        kw = kva * pf

        machine_id = "COMPRESSOR_02" if spike_active else MACHINES[self._tick % len(MACHINES)]
        self._tick += 1

        return {
            "timestamp": ts.isoformat(),
            "kw": round(kw, 2),
            "kva": round(kva, 2),
            "power_factor": round(pf, 4),
            "machine_id": machine_id,
            "spike_active": spike_active,
        }


if __name__ == "__main__":
    path = generate_historical_load()
    print(f"Generated historical load dataset at {path}")
