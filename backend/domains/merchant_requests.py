"""Pure merchant request SLA deadline calculation rules.

This module owns merchant request deadline calculation while the shared service
passes current UTC time and retains validation, SQL, request writes, and
public method contracts.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

IMMEDIATE_ACTION_TYPES = ("request_order", "immediate_order")
IMMEDIATE_CATEGORY_SLUG = "dining-food"


def calculate_request_deadline(
    business: dict,
    action_type: str,
    requested_time: Optional[datetime] = None,
    *,
    now_utc: Optional[datetime] = None,
) -> datetime:
    """Compute the UTC SLA deadline for a merchant request."""
    current_utc = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)

    if action_type in IMMEDIATE_ACTION_TYPES or business.get("category_slug") == IMMEDIATE_CATEGORY_SLUG:
        return current_utc + timedelta(minutes=15)

    deadline = current_utc + timedelta(hours=2)
    if requested_time:
        req_utc = requested_time if requested_time.tzinfo else requested_time.replace(tzinfo=timezone.utc)
        if req_utc < deadline and req_utc > current_utc:
            deadline = req_utc
    return deadline


def get_business_interest_count(connection_factory, business_id: str) -> int:
    """Return the integer count of customer interest signals for a business."""
    conn = connection_factory()
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM merchant_interest WHERE business_id = ?",
            (business_id,),
        ).fetchone()[0]
        return int(count)
    finally:
        conn.close()
