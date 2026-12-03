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


def format_driver_active_job(row) -> dict:
    """Format one active driver job row with PII masking and travel-ordered stops."""
    j = dict(row)
    # Build travel-ordered stops with customer PII redacted for driver privacy
    p_lat = j.get("pickup_pin_lat") or 19.755
    p_lng = j.get("pickup_pin_lng") or -70.515
    d_lat = j.get("destination_lat") or 19.758
    d_lng = j.get("destination_lng") or -70.510

    raw_name = (j.get("customer_name") or "Customer").strip()
    parts = raw_name.split()
    display_name = f"{parts[0]} {parts[1][0]}." if len(parts) > 1 else raw_name
    entrance_note = j.get("destination_entrance_note") or "Use Google Maps pin (contact via Mavunqo Dispatch)"

    j["customer_display_name"] = display_name
    j["customer_name"] = display_name
    j["customer_phone"] = "Protected (Mavunqo Dispatch)"
    j["delivery_address"] = entrance_note
    j["entrance_note"] = entrance_note

    j["stops"] = [
        {
            "stop_type": "pickup",
            "title": f"1. Collect from {j['business_name']}",
            "lat": p_lat,
            "lng": p_lng,
            "entrance_note": j.get("pickup_pin_note") or "Storefront entrance",
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={p_lat},{p_lng}",
        },
        {
            "stop_type": "dropoff",
            "title": f"2. Deliver to {display_name}",
            "lat": d_lat,
            "lng": d_lng,
            "entrance_note": entrance_note,
            "amount_due": f"{j['cash_due'] or j['total']} {j['currency']}",
            "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={d_lat},{d_lng}",
        },
    ]
    return j


def format_driver_active_jobs(rows) -> list[dict]:
    """Format all active driver job rows preserving query row order."""
    return [format_driver_active_job(r) for r in rows]


def get_driver_earnings(connection_factory, status: Optional[str] = None) -> list[dict]:
    """Return driver earnings records ordered newest-first, optionally filtered by status."""
    conn = connection_factory()
    try:
        sql = """SELECT e.*, d.full_name AS driver_name, o.order_number
                 FROM driver_earnings e JOIN drivers d ON e.driver_id = d.id
                 JOIN orders o ON e.order_id = o.id"""
        params = []
        if status:
            sql += " WHERE e.status = ?"
            params.append(status)
        sql += " ORDER BY e.created_at DESC"
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()
