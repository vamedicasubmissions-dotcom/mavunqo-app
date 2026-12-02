"""Pure business-hours formatting rules.

This module owns JSON business-hours formatting while `MavunqoService` retains
caller flow, AI concierge logic, and public method contracts.
"""

import json
from typing import Any, Optional

HOURS_KEY_LABELS = {
    "monday_saturday": {"en": "Monday – Saturday", "es": "Lunes – Sábado", "fr": "Lundi – Samedi"},
    "monday_friday": {"en": "Monday – Friday", "es": "Lunes – Viernes", "fr": "Lundi – Vendredi"},
    "sunday": {"en": "Sunday", "es": "Domingo", "fr": "Dimanche"},
    "saturday": {"en": "Saturday", "es": "Sábado", "fr": "Samedi"},
    "daily": {"en": "Daily", "es": "Todos los días", "fr": "Tous les jours"},
}


def format_business_hours(hours_json_raw: str, lang: str = "en") -> str:
    """Format a JSON hours object into localized, semicolon-separated display text."""
    try:
        hours_obj = json.loads(hours_json_raw or "{}")
    except Exception:
        hours_obj = {}
    if not isinstance(hours_obj, dict) or not hours_obj:
        return ""

    parts = []
    for k, v in hours_obj.items():
        kl = str(k).lower()
        if kl in HOURS_KEY_LABELS:
            label = HOURS_KEY_LABELS[kl].get(lang, HOURS_KEY_LABELS[kl]["en"])
        else:
            label = " – ".join(w.capitalize() for w in kl.split("_") if w)
        val = str(v)
        if val.strip().lower() == "closed":
            val = "Cerrado" if lang == "es" else ("Fermé" if lang == "fr" else "Closed")
        parts.append(f"{label}: {val}")
    return "; ".join(parts)


def parse_storefront_hours(hours_json_raw: Optional[str]) -> Any:
    """Parse storefront hours JSON, preserving decoded values or `{}` on empty/malformed."""
    if hours_json_raw:
        try:
            return json.loads(hours_json_raw)
        except Exception:
            return {}
    return {}
