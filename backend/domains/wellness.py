"""Wellness appointment scheduling domain.

This module owns wellness-specific scheduling rules while the shared service
continues to expose the application's stable public method contracts.
"""

import uuid
from datetime import datetime, timedelta


def travel_buffer_minutes(
    origin_location_id: str,
    dest_location_id: str,
    service_mode: str = "mobile_visit",
) -> int:
    """Return the turnaround and travel buffer required between appointments."""
    if service_mode == "in_shop":
        return 15
    if not origin_location_id or not dest_location_id or origin_location_id == dest_location_id:
        return 30
    pair = {origin_location_id, dest_location_id}
    if pair in (
        {"loc_puerto_plata", "loc_montellano"},
        {"loc_montellano", "loc_sosua"},
    ):
        return 45
    return 60


def book_appointment(
    connection_factory,
    business_id: str,
    service_name: str,
    customer_name: str,
    customer_phone: str,
    start_at: str,
    end_at: str,
    location_id: str = "loc_puerto_plata",
    service_mode: str = "mobile_visit",
    price: float = 0.0,
    service_id: str = None,
    notes: str = None,
):
    """Book a wellness appointment with travel and availability enforcement."""
    start_dt = datetime.fromisoformat(start_at)
    end_dt = datetime.fromisoformat(end_at)
    if end_dt <= start_dt:
        raise ValueError("Appointment end_at must be after start_at.")

    conn = connection_factory()
    try:
        biz = conn.execute(
            "SELECT id, primary_location_id, custom_commission_rate FROM businesses WHERE id = ? AND status = 'approved'",
            (business_id,),
        ).fetchone()
        if not biz:
            raise ValueError("Approved wellness business not found.")

        buffer_min = travel_buffer_minutes(
            biz["primary_location_id"], location_id, service_mode
        )
        padded_start = (start_dt - timedelta(minutes=buffer_min)).strftime("%Y-%m-%dT%H:%M")
        padded_end = (end_dt + timedelta(minutes=buffer_min)).strftime("%Y-%m-%dT%H:%M")

        conflict = conn.execute(
            """
            SELECT id, start_at, end_at FROM appointments
            WHERE business_id = ? AND status IN ('pending', 'confirmed')
              AND start_at < ? AND end_at > ?
            LIMIT 1
            """,
            (business_id, padded_end, padded_start),
        ).fetchone()
        if conflict:
            raise ValueError("Selected time overlaps an existing booking or required travel buffer.")

        blocked = conn.execute(
            """
            SELECT id FROM provider_availability
            WHERE business_id = ? AND block_start < ? AND block_end > ?
            LIMIT 1
            """,
            (business_id, end_at, start_at),
        ).fetchone()
        if blocked:
            raise ValueError("Provider is unavailable during this time block.")

        appt_id = f"appt_{uuid.uuid4().hex[:12]}"
        appt_code = f"WL-{uuid.uuid4().hex[:6].upper()}"
        comm_rate = float(biz["custom_commission_rate"] or 0.10)
        conn.execute(
            """
            INSERT INTO appointments (
                id, appointment_code, business_id, service_id, service_name, service_mode,
                location_id, customer_name, customer_phone, start_at, end_at,
                travel_buffer_min, price, currency, commission_rate, status, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DOP', ?, 'confirmed', ?)
            """,
            (
                appt_id,
                appt_code,
                business_id,
                service_id,
                service_name,
                service_mode,
                location_id,
                customer_name,
                customer_phone,
                start_at,
                end_at,
                buffer_min,
                float(price or 0.0),
                comm_rate,
                notes,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "id": appt_id,
        "appointment_code": appt_code,
        "business_id": business_id,
        "start_at": start_at,
        "end_at": end_at,
        "travel_buffer_min": buffer_min,
        "commission_rate": comm_rate,
        "status": "confirmed",
    }
