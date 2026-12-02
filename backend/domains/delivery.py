"""Pure delivery availability decision rules.

This module owns pure delivery availability evaluation while the shared service
retains SQL queries, fee calculation, and public method contracts.
"""

from typing import Optional


def evaluate_delivery_availability(
    *,
    override_active: bool,
    is_paused_manual: bool,
    pause_reason: Optional[str],
    online_driver_count: int,
    active_deliveries: int,
    total_capacity: int,
) -> tuple[bool, str]:
    """Evaluate delivery availability and return `(delivery_available, reason)`."""
    if override_active:
        return True, "Manager capacity override active"
    if is_paused_manual:
        return False, pause_reason or "Delivery temporarily paused by operations."
    if online_driver_count == 0:
        return False, "No motorcycle drivers currently available in this area."
    if active_deliveries >= total_capacity:
        return False, "Motorcycle delivery is at maximum safe capacity. Pickup available immediately."
    return True, "Delivery available"
