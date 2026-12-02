"""Pure WhatsApp merchant onboarding category classification rules.

This module owns category keyword classification while
`backend/whatsapp_onboarding.py` retains messaging, sensitive fields, reminders,
persistence, and service contracts.
"""

from typing import Optional

CATEGORY_KEYWORD_GROUPS = (
    ("food", ("food", "restaurant", "restaurante", "comida", "cafe", "bar", "colmado")),
    ("wellness", ("massage", "masaje", "spa", "beauty", "belleza", "salon", "therapy", "terapia", "health", "salud")),
    ("lodging", ("hotel", "villa", "hostel", "lodging", "alojamiento", "rental", "hospedaje")),
    ("tours", ("tour", "excursion", "waterfall", "charcos", "catamaran", "activity", "actividad")),
    ("auto", ("auto", "car", "vehicle", "vehiculo", "mechanic", "mecanico", "dealer", "rent a car")),
    ("professional", ("legal", "law", "abogado", "account", "contable", "insurance", "seguro", "consult")),
    ("retail", ("retail", "tienda", "fashion", "ropa", "grocery", "market", "shop")),
)


def classify_onboarding_category(value: Optional[str]) -> str:
    """Classify an onboarding category string using ordered keyword-group matching."""
    text = (value or "").lower()
    for key, terms in CATEGORY_KEYWORD_GROUPS:
        if any(term in text for term in terms):
            return key
    return "general"
