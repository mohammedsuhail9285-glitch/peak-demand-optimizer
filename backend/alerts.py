"""WhatsApp alert manager with 15-minute per-type cooldown and Twilio integration."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import httpx

logger = logging.getLogger("voltguard.alerts")

COOLDOWN_MINUTES = 15

MACHINE_ADVICE = {
    "COMPRESSOR_02": "Delay Compressor #2 startup by 20 mins & shed auxiliary air-dryer.",
    "RING_FRAME_01": "Stagger Ring Frame #1 batch restart by 15 mins to flatten peak.",
    "CARDING_03": "Pause Carding Line #3 feed for 15 mins until demand drops below 430 kVA.",
    "CHILLER_04": "Raise Chiller #4 setpoint by 2°C for 20 mins to shed ~45 kVA.",
}


class AlertManager:
    """In-memory alert log with 15-minute cooldown and optional Twilio WhatsApp dispatch."""

    def __init__(self, cooldown_minutes: int = COOLDOWN_MINUTES) -> None:
        self.cooldown = timedelta(minutes=cooldown_minutes)
        self._last_sent: dict[str, datetime] = {}
        self._history: list[dict[str, Any]] = []

    def _recommend_action(self, machine_id: str) -> str:
        return MACHINE_ADVICE.get(
            machine_id,
            "Delay Compressor #2 by 20 mins and stagger heavy inductive motor starts.",
        )

    def _send_twilio_whatsapp(self, body: str) -> tuple[bool, str]:
        sid = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
        token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
        from_num = os.getenv("TWILIO_WHATSAPP_FROM", "").strip()
        to_num = os.getenv("ALERT_WHATSAPP_TO", "").strip()

        if not (sid and token and from_num and to_num):
            return False, "simulated"

        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
        try:
            resp = httpx.post(
                url,
                data={"From": from_num, "To": to_num, "Body": body},
                auth=(sid, token),
                timeout=8.0,
            )
            if 200 <= resp.status_code < 300:
                return True, "twilio_whatsapp"
            logger.warning("Twilio API returned %s: %s", resp.status_code, resp.text)
            return False, f"simulated (twilio_http_{resp.status_code})"
        except Exception as exc:
            logger.warning("Twilio request failed (%s); falling back to simulated log.", exc)
            return False, "simulated"

    def maybe_trigger_alert(
        self,
        alert_type: str,
        predicted_kva: float,
        sanctioned_kva: float,
        machine_id: str,
        penalty_inr: float,
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        """Trigger a WhatsApp alert if cooldown has elapsed for `alert_type`."""
        ts = now or datetime.now(timezone.utc)
        last = self._last_sent.get(alert_type)
        if last is not None and (ts - last) < self.cooldown:
            return None

        action = self._recommend_action(machine_id)
        excess = max(0.0, predicted_kva - sanctioned_kva)
        message = (
            f"[VoltGuard {alert_type}] Predicted 30-min demand: {predicted_kva:.1f} kVA "
            f"(Limit: {sanctioned_kva:.0f} kVA, Excess: {excess:.1f} kVA). "
            f"Action: {action} Est. penalty avoided: ₹{penalty_inr:,.0f}."
        )

        sent_real, channel = self._send_twilio_whatsapp(message)
        if not sent_real:
            logger.info("SIMULATED WHATSAPP ALERT: %s", message)

        alert_record = {
            "id": str(uuid4())[:8],
            "timestamp": ts.isoformat(),
            "alert_type": alert_type,
            "predicted_kva": round(predicted_kva, 2),
            "sanctioned_kva": round(sanctioned_kva, 2),
            "machine_id": machine_id,
            "recommended_action": action,
            "penalty_avoided_inr": round(penalty_inr, 2),
            "channel": channel,
            "message": message,
        }

        self._last_sent[alert_type] = ts
        self._history.insert(0, alert_record)
        if len(self._history) > 100:
            self._history = self._history[:100]

        return alert_record

    def get_alerts(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return recent alert history (newest first)."""
        return self._history[:limit]

    def total_penalty_avoided_inr(self) -> float:
        """Return cumulative ₹ penalty avoided across recorded interventions."""
        return round(sum(a["penalty_avoided_inr"] for a in self._history), 2)
