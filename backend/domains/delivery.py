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


def get_dispatcher_queue(connection_factory) -> dict:
    """Return active delivery orders and drivers ordered for central dispatch."""
    conn = connection_factory()
    try:
        orders = conn.execute(
            """
            SELECT o.*, b.trading_name as business_name, b.pickup_pin_lat, b.pickup_pin_lng, b.pickup_pin_note,
                   b.address as business_address, d.driver_id, d.status as dispatch_status, drv.full_name as driver_name
            FROM orders o
            JOIN businesses b ON o.business_id = b.id
            LEFT JOIN delivery_dispatches d ON o.id = d.order_id
            LEFT JOIN drivers drv ON d.driver_id = drv.id
            WHERE o.fulfillment_type = 'delivery' AND o.status IN ('accepted', 'in_kitchen', 'ready')
            ORDER BY o.created_at ASC
            """
        ).fetchall()
        drivers = conn.execute(
            """
            SELECT id, full_name, phone, vehicle_type, status,
                   max_concurrent_orders, location_id, created_at, updated_at
            FROM drivers
            ORDER BY full_name ASC
            """
        ).fetchall()
        return {"orders": [dict(o) for o in orders], "drivers": [dict(d) for d in drivers]}
    finally:
        conn.close()
