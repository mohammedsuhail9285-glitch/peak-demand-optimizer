"""TNPDCL HT-I Electricity Bill PDF Parser using PyMuPDF (fitz) and regex."""

from __future__ import annotations

import re
from typing import Any

import fitz  # PyMuPDF

from tariffs import calculate_monthly_audit

SAMPLE_BILL_DATA = {
    "contract_kva": 500.0,
    "recorded_md_kva": 538.0,
    "total_kwh": 168500.0,
    "peak_kwh": 52400.0,
    "night_kwh": 41200.0,
    "power_factor": 0.87,
    "consumer_name": "Sri Lakshmi Spinning Mills Pvt Ltd (HT SC No: 049210884)",
    "billing_month": "November 2026",
}


def generate_sample_tnpdcl_pdf_bytes() -> bytes:
    """Create a realistic in-memory TNPDCL HT-I bill PDF for demo & testing."""
    doc = fitz.open()
    page = doc.new_page()
    lines = [
        "TAMIL NADU POWER DISTRIBUTION CORPORATION LTD (TNPDCL)",
        "HT-I INDUSTRIAL TARIFF BILLING STATEMENT",
        f"Consumer: {SAMPLE_BILL_DATA['consumer_name']}",
        f"Billing Month: {SAMPLE_BILL_DATA['billing_month']}",
        "------------------------------------------------------------",
        f"Contract Demand (Sanctioned): {SAMPLE_BILL_DATA['contract_kva']:.0f} kVA",
        f"Recorded Maximum Demand (MD): {SAMPLE_BILL_DATA['recorded_md_kva']:.1f} kVA",
        f"Total Energy Consumption: {SAMPLE_BILL_DATA['total_kwh']:.0f} kWh",
        f"Peak ToD Consumption (06-10, 18-22): {SAMPLE_BILL_DATA['peak_kwh']:.0f} kWh",
        f"Night ToD Consumption (22-05): {SAMPLE_BILL_DATA['night_kwh']:.0f} kWh",
        f"Average Power Factor (PF): {SAMPLE_BILL_DATA['power_factor']:.2f}",
    ]
    y = 72
    for line in lines:
        page.insert_text((50, y), line, fontsize=11)
        y += 22
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _extract_number(text: str, patterns: list[str], default: float) -> float:
    """Search text with ordered regex patterns and return first parsed float or default."""
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            raw = match.group(1).replace(",", "").strip()
            try:
                return float(raw)
            except ValueError:
                continue
    return default


def parse_bill_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    """Extract HT-I metrics from PDF bytes and compute itemized TNPDCL monthly waste audit."""
    extracted_text = ""
    parse_mode = "pymupdf_regex"

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        extracted_text = "\n".join(page.get_text("text") for page in doc)
        doc.close()
    except Exception:
        parse_mode = "fallback_sample"

    if not extracted_text.strip():
        parse_mode = "fallback_sample"
        contract_kva = SAMPLE_BILL_DATA["contract_kva"]
        recorded_md_kva = SAMPLE_BILL_DATA["recorded_md_kva"]
        total_kwh = SAMPLE_BILL_DATA["total_kwh"]
        peak_kwh = SAMPLE_BILL_DATA["peak_kwh"]
        night_kwh = SAMPLE_BILL_DATA["night_kwh"]
        power_factor = SAMPLE_BILL_DATA["power_factor"]
    else:
        contract_kva = _extract_number(
            extracted_text,
            [
                r"(?:contract|sanctioned)\s*demand[^0-9]*([\d,]+(?:\.\d+)?)\s*kVA",
                r"CMD[^0-9]*([\d,]+(?:\.\d+)?)",
            ],
            SAMPLE_BILL_DATA["contract_kva"],
        )
        recorded_md_kva = _extract_number(
            extracted_text,
            [
                r"recorded\s*(?:maximum\s*demand|md)[^0-9]*([\d,]+(?:\.\d+)?)\s*kVA",
                r"RMD[^0-9]*([\d,]+(?:\.\d+)?)",
            ],
            SAMPLE_BILL_DATA["recorded_md_kva"],
        )
        total_kwh = _extract_number(
            extracted_text,
            [
                r"total\s*(?:energy\s*)?(?:consumption|kwh)[^0-9]*([\d,]+(?:\.\d+)?)\s*kWh",
                r"billed\s*units[^0-9]*([\d,]+(?:\.\d+)?)",
            ],
            SAMPLE_BILL_DATA["total_kwh"],
        )
        peak_kwh = _extract_number(
            extracted_text,
            [
                r"peak\s*(?:tod\s*)?(?:consumption|kwh|hours)[^:]*[:\-]?\s*([\d,]+(?:\.\d+)?)\s*kWh",
                r"peak\s*energy[^0-9]*([\d,]+(?:\.\d+)?)",
            ],
            round(total_kwh * 0.31, 2),
        )
        night_kwh = _extract_number(
            extracted_text,
            [
                r"night\s*(?:tod\s*)?(?:consumption|kwh|hours)[^:]*[:\-]?\s*([\d,]+(?:\.\d+)?)\s*kWh",
            ],
            round(total_kwh * 0.24, 2),
        )
        power_factor = _extract_number(
            extracted_text,
            [
                r"(?:average\s*)?power\s*factor(?:\s*\(pf\))?[^0-9]*([01](?:\.\d+)?)",
                r"\bPF\b[^0-9]*([01](?:\.\d+)?)",
            ],
            SAMPLE_BILL_DATA["power_factor"],
        )

    audit = calculate_monthly_audit(
        contract_kva=contract_kva,
        recorded_md_kva=recorded_md_kva,
        total_kwh=total_kwh,
        peak_kwh=peak_kwh,
        power_factor=power_factor,
        night_kwh=night_kwh,
    )
    audit["parse_mode"] = parse_mode
    return audit
