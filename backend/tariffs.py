"""TNPDCL HT-I Industrial Tariff & Billing Engine."""

from __future__ import annotations

from datetime import datetime
from typing import Any

BASE_ENERGY_RATE_INR = 7.50  # ₹ per kWh
MD_RATE_INR_PER_KVA = 608.0  # ₹ per kVA per month
BILLABLE_MD_FLOOR_RATIO = 0.90  # 90% of sanctioned demand
EXCESS_MD_MULTIPLIER = 2.0  # 2x MD rate on excess kVA
TOD_PEAK_SURCHARGE_RATE = 0.25  # +25% during 06:00-10:00 and 18:00-22:00
TOD_NIGHT_REBATE_RATE = 0.05  # -5% during 22:00-05:00
PF_THRESHOLD = 0.90
PF_PENALTY_RATE_PER_001 = 0.015  # 1.5% of energy charges per 0.01 below 0.90


def is_peak_tod(dt: datetime) -> bool:
    """Return True if dt falls in TNPDCL HT-I peak hours (06:00-10:00 or 18:00-22:00)."""
    hour = dt.hour
    return (6 <= hour < 10) or (18 <= hour < 22)


def is_night_tod(dt: datetime) -> bool:
    """Return True if dt falls in TNPDCL HT-I night rebate hours (22:00-05:00)."""
    hour = dt.hour
    return hour >= 22 or hour < 5


def calculate_monthly_audit(
    contract_kva: float,
    recorded_md_kva: float,
    total_kwh: float,
    peak_kwh: float,
    power_factor: float,
    night_kwh: float = 0.0,
) -> dict[str, Any]:
    """Calculate itemized TNPDCL HT-I monthly electricity bill and avoidable waste audit."""
    contract_kva = max(0.0, float(contract_kva))
    recorded_md_kva = max(0.0, float(recorded_md_kva))
    total_kwh = max(0.0, float(total_kwh))
    peak_kwh = max(0.0, min(float(peak_kwh), total_kwh))
    night_kwh = max(0.0, min(float(night_kwh), max(0.0, total_kwh - peak_kwh)))
    power_factor = max(0.0, min(1.0, float(power_factor)))

    # 1. Energy charges
    base_energy_charge = total_kwh * BASE_ENERGY_RATE_INR
    tod_peak_surcharge = peak_kwh * BASE_ENERGY_RATE_INR * TOD_PEAK_SURCHARGE_RATE
    tod_night_rebate = night_kwh * BASE_ENERGY_RATE_INR * TOD_NIGHT_REBATE_RATE

    # 2. Maximum Demand (MD) charges & excess penalty
    min_billable_md = BILLABLE_MD_FLOOR_RATIO * contract_kva
    billable_md_kva = max(recorded_md_kva, min_billable_md)
    base_md_charge = billable_md_kva * MD_RATE_INR_PER_KVA

    excess_kva = max(0.0, recorded_md_kva - contract_kva)
    excess_md_penalty = excess_kva * MD_RATE_INR_PER_KVA * EXCESS_MD_MULTIPLIER

    # Ratchet waste: extra MD billed above 90% floor up to contract_kva
    # (or if excess occurred, the excess penalty itself is avoidable waste)
    underutilized_md_kva = max(0.0, min_billable_md - recorded_md_kva)

    # 3. Power Factor (PF) penalty
    pf_penalty = 0.0
    pf_drop_steps = 0.0
    if power_factor < PF_THRESHOLD:
        pf_drop_steps = (PF_THRESHOLD - power_factor) / 0.01
        pf_penalty = base_energy_charge * PF_PENALTY_RATE_PER_001 * pf_drop_steps

    total_bill = (
        base_energy_charge
        + tod_peak_surcharge
        - tod_night_rebate
        + base_md_charge
        + excess_md_penalty
        + pf_penalty
    )

    avoidable_waste = excess_md_penalty + tod_peak_surcharge + pf_penalty

    recommendations: list[str] = []
    if excess_kva > 0:
        recommendations.append(
            f"Stagger heavy motor/compressor starts to shave {excess_kva:.1f} kVA excess MD "
            f"and save ₹{excess_md_penalty:,.0f}/month."
        )
    if peak_kwh > 0:
        shiftable_savings = peak_kwh * 0.30 * BASE_ENERGY_RATE_INR * (TOD_PEAK_SURCHARGE_RATE + TOD_NIGHT_REBATE_RATE)
        recommendations.append(
            f"Shift 30% of peak-window batch loads ({peak_kwh * 0.30:,.0f} kWh) to 22:00–05:00 "
            f"night hours to save ~₹{shiftable_savings:,.0f}/month."
        )
    if power_factor < PF_THRESHOLD:
        recommendations.append(
            f"Restore APFC capacitor bank to lift PF from {power_factor:.2f} to >=0.95 "
            f"and eliminate ₹{pf_penalty:,.0f}/month PF penalty."
        )
    if underutilized_md_kva > 20:
        recommendations.append(
            f"Recorded MD ({recorded_md_kva:.1f} kVA) is {underutilized_md_kva:.1f} kVA below "
            f"the 90% minimum billing floor ({min_billable_md:.1f} kVA); evaluate contract demand right-sizing."
        )
    if not recommendations:
        recommendations.append("Plant load profile is well-optimized within TNPDCL HT-I thresholds.")

    return {
        "inputs": {
            "contract_kva": round(contract_kva, 2),
            "recorded_md_kva": round(recorded_md_kva, 2),
            "total_kwh": round(total_kwh, 2),
            "peak_kwh": round(peak_kwh, 2),
            "night_kwh": round(night_kwh, 2),
            "power_factor": round(power_factor, 4),
        },
        "charges_inr": {
            "base_energy_charge": round(base_energy_charge, 2),
            "tod_peak_surcharge": round(tod_peak_surcharge, 2),
            "tod_night_rebate": round(tod_night_rebate, 2),
            "billable_md_kva": round(billable_md_kva, 2),
            "base_md_charge": round(base_md_charge, 2),
            "excess_kva": round(excess_kva, 2),
            "excess_md_penalty": round(excess_md_penalty, 2),
            "pf_penalty": round(pf_penalty, 2),
            "total_bill": round(total_bill, 2),
            "avoidable_waste": round(avoidable_waste, 2),
        },
        "recommendations": recommendations,
    }


def estimate_breach_penalty(predicted_kva: float, sanctioned_kva: float) -> dict[str, Any]:
    """Estimate monthly financial penalty if predicted kVA breaches sanctioned or 90% warning limits."""
    predicted_kva = max(0.0, float(predicted_kva))
    sanctioned_kva = max(1.0, float(sanctioned_kva))

    warning_limit = BILLABLE_MD_FLOOR_RATIO * sanctioned_kva
    excess_kva = max(0.0, predicted_kva - sanctioned_kva)
    excess_penalty_inr = excess_kva * MD_RATE_INR_PER_KVA * EXCESS_MD_MULTIPLIER

    # Ratchet impact: every kVA above the 90% floor raises the monthly MD bill by ₹608/kVA
    ratchet_above_floor_kva = max(0.0, min(predicted_kva, sanctioned_kva) - warning_limit)
    ratchet_charge_inr = ratchet_above_floor_kva * MD_RATE_INR_PER_KVA

    total_penalty_risk_inr = excess_penalty_inr + ratchet_charge_inr

    if predicted_kva >= sanctioned_kva:
        risk_level = "CRITICAL"
    elif predicted_kva >= warning_limit:
        risk_level = "WARNING"
    else:
        risk_level = "NORMAL"

    return {
        "predicted_kva": round(predicted_kva, 2),
        "sanctioned_kva": round(sanctioned_kva, 2),
        "warning_limit_kva": round(warning_limit, 2),
        "excess_kva": round(excess_kva, 2),
        "excess_penalty_inr": round(excess_penalty_inr, 2),
        "ratchet_charge_inr": round(ratchet_charge_inr, 2),
        "estimated_penalty_inr": round(total_penalty_risk_inr, 2),
        "risk_level": risk_level,
    }


# Typical 24-hour industrial spinning-mill hourly demand profile (kVA)
DEFAULT_24H_PROFILE_KVA = [
    305.0, 298.0, 292.0, 290.0, 295.0, 315.0,  # 00:00 - 05:00 (Night)
    435.0, 472.0, 495.0, 488.0, 415.0, 405.0,  # 06:00 - 11:00 (Morning Peak 06-10)
    398.0, 392.0, 388.0, 395.0, 402.0, 418.0,  # 12:00 - 17:00 (Day Normal)
    468.0, 512.0, 504.0, 462.0, 330.0, 312.0,  # 18:00 - 23:00 (Evening Peak 18-22)
]


def simulate_load_optimization(
    sanctioned_kva: float = 500.0,
    shiftable_pct: float = 15.0,
    battery_kwh: float = 100.0,
    battery_kw: float = 60.0,
) -> dict[str, Any]:
    """Simulate 24-hour ToD load shifting + BESS peak shaving under TNPDCL HT-I rules."""
    sanctioned_kva = max(50.0, float(sanctioned_kva))
    shift_ratio = max(0.0, min(0.45, float(shiftable_pct) / 100.0))
    battery_kwh = max(0.0, float(battery_kwh))
    battery_kw = max(0.0, float(battery_kw))

    scale = sanctioned_kva / 500.0
    baseline_kva = [round(v * scale, 1) for v in DEFAULT_24H_PROFILE_KVA]

    # Step 1: Shift deferrable load from peak ToD hours (06-10, 18-22) to night hours (22-05)
    peak_hours = [h for h in range(24) if (6 <= h < 10) or (18 <= h < 22)]
    night_hours = [h for h in range(24) if h >= 22 or h < 5]

    shifted_kva = list(baseline_kva)
    total_shifted_energy = 0.0
    for h in peak_hours:
        delta = shifted_kva[h] * shift_ratio
        shifted_kva[h] -= delta
        total_shifted_energy += delta

    night_add_per_hour = total_shifted_energy / max(1, len(night_hours))
    for h in night_hours:
        shifted_kva[h] += night_add_per_hour

    # Step 2: BESS peak-shaving dispatch (charge at night, discharge during highest peak hours)
    optimized_kva = list(shifted_kva)
    if battery_kwh > 0 and battery_kw > 0:
        usable_kwh = battery_kwh * 0.90  # 90% usable DoD/efficiency
        target_cap = BILLABLE_MD_FLOOR_RATIO * sanctioned_kva
        # Discharge during hours above target_cap (highest first)
        discharge_hours = sorted(
            [h for h in range(24) if optimized_kva[h] > target_cap],
            key=lambda h: optimized_kva[h],
            reverse=True,
        )
        remaining_energy = usable_kwh
        discharged_total = 0.0
        for h in discharge_hours:
            if remaining_energy <= 0:
                break
            needed = optimized_kva[h] - target_cap
            shave = min(needed, battery_kw, remaining_energy)
            optimized_kva[h] -= shave
            remaining_energy -= shave
            discharged_total += shave

        # Recharge from night hours
        if discharged_total > 0:
            charge_per_hour = discharged_total / max(1, len(night_hours))
            for h in night_hours:
                optimized_kva[h] += charge_per_hour

    optimized_kva = [round(v, 1) for v in optimized_kva]

    def _monthly_cost(hourly_kva: list[float]) -> dict[str, float]:
        pf = 0.93
        daily_energy_cost = 0.0
        for h, kva in enumerate(hourly_kva):
            kwh = kva * pf
            if (6 <= h < 10) or (18 <= h < 22):
                rate = BASE_ENERGY_RATE_INR * (1.0 + TOD_PEAK_SURCHARGE_RATE)
            elif h >= 22 or h < 5:
                rate = BASE_ENERGY_RATE_INR * (1.0 - TOD_NIGHT_REBATE_RATE)
            else:
                rate = BASE_ENERGY_RATE_INR
            daily_energy_cost += kwh * rate

        monthly_energy = daily_energy_cost * 30.0
        peak_md = max(hourly_kva)
        billable_md = max(peak_md, BILLABLE_MD_FLOOR_RATIO * sanctioned_kva)
        excess_md = max(0.0, peak_md - sanctioned_kva)
        monthly_md_cost = (billable_md * MD_RATE_INR_PER_KVA) + (
            excess_md * MD_RATE_INR_PER_KVA * EXCESS_MD_MULTIPLIER
        )
        return {
            "peak_md_kva": round(peak_md, 1),
            "monthly_energy_inr": round(monthly_energy, 2),
            "monthly_md_inr": round(monthly_md_cost, 2),
            "monthly_total_inr": round(monthly_energy + monthly_md_cost, 2),
        }

    base_cost = _monthly_cost(baseline_kva)
    opt_cost = _monthly_cost(optimized_kva)
    monthly_savings = max(0.0, round(base_cost["monthly_total_inr"] - opt_cost["monthly_total_inr"], 2))
    peak_shaved_kva = max(0.0, round(base_cost["peak_md_kva"] - opt_cost["peak_md_kva"], 1))
    peak_reduction_pct = round(
        (peak_shaved_kva / max(1.0, base_cost["peak_md_kva"])) * 100.0, 1
    )

    hours = [f"{h:02d}:00" for h in range(24)]
    return {
        "hours": hours,
        "baseline_kva": baseline_kva,
        "optimized_kva": optimized_kva,
        "sanctioned_kva": sanctioned_kva,
        "warning_limit_kva": round(BILLABLE_MD_FLOOR_RATIO * sanctioned_kva, 1),
        "baseline_summary": base_cost,
        "optimized_summary": opt_cost,
        "savings": {
            "monthly_savings_inr": monthly_savings,
            "annual_savings_inr": round(monthly_savings * 12.0, 2),
            "peak_shaved_kva": peak_shaved_kva,
            "peak_reduction_pct": peak_reduction_pct,
        },
    }
