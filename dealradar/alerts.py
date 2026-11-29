from __future__ import annotations

import json
from urllib.request import Request, urlopen

from .models import DealSignal


def format_alert(signal: DealSignal) -> str:
    observation = signal.observation
    icon = {"urgent": "🚨", "excellent": "🔥", "notable": "✨"}.get(signal.severity, "•")
    reasons = "; ".join(signal.reasons) or "unusual price"
    discount = (
        f" — {observation.advertised_discount_percent}% OFF"
        if observation.advertised_discount_percent is not None
        else ""
    )
    return (
        f"{icon} {signal.severity.upper()} DEAL ({signal.score}/100)\n"
        f"{observation.title}\n"
        f"${observation.price:,.2f} at {observation.retailer}{discount} — {reasons}\n"
        f"{observation.url}"
    )


def send_webhook(signal: DealSignal, url: str, *, kind: str = "discord") -> None:
    message = format_alert(signal)
    if kind == "discord":
        payload = {"content": message}
    else:
        payload = {
            "text": message,
            "score": signal.score,
            "severity": signal.severity,
            "deal": signal.observation.to_dict(),
        }
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "DealRadar/0.1"},
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        if response.status >= 400:
            raise RuntimeError(f"Webhook returned HTTP {response.status}")
