"""Reusable tenant-isolated private calendar for any MAVUNQO business.

The module deliberately reuses existing storage:
- ``platform_settings`` stores the per-business feature flag.
- ``provider_availability`` stores staff-created private blocks.
- ``appointments`` and ``merchant_requests`` are read into one private view.

It does not implement checkout, payments, or external calendar sync.
"""

import uuid
from datetime import datetime


SETTING_PREFIX = "private_calendar_enabled:"
PRIVATE_SOURCE = "private_calendar"


def _parse_datetime(value: str, field_name: str) -> datetime:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid ISO-8601 date and time.") from exc


def _setting_key(business_id: str) -> str:
    return f"{SETTING_PREFIX}{business_id}"


def _require_access(conn, user_id: str, business_id: str):
    user = conn.execute(
        "SELECT id, role FROM users WHERE id = ?", (str(user_id or "").strip(),)
    ).fetchone()
    if not user:
        raise PermissionError("Authenticated user is required.")

    business = conn.execute(
        "SELECT id, owner_id, trading_name FROM businesses WHERE id = ?",
        (str(business_id or "").strip(),),
    ).fetchone()
    if not business:
        raise ValueError("Business not found.")
    if user["role"] != "admin" and business["owner_id"] != user["id"]:
        raise PermissionError("Calendar access denied for this business.")
    return business


def _is_enabled(conn, business_id: str) -> bool:
    row = conn.execute(
        "SELECT value FROM platform_settings WHERE key = ?", (_setting_key(business_id),)
    ).fetchone()
    return bool(row and str(row["value"]).strip().lower() in {"1", "true", "yes", "on"})


def set_calendar_enabled(connection_factory, *, user_id: str, business_id: str, enabled: bool):
    """Enable or disable the reusable calendar for one authorized business."""
    conn = connection_factory()
    try:
        business = _require_access(conn, user_id, business_id)
        conn.execute(
            """INSERT INTO platform_settings (key, value, updated_at)
               VALUES (?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(key) DO UPDATE SET
                   value = excluded.value,
                   updated_at = CURRENT_TIMESTAMP""",
            (_setting_key(business_id), "1" if enabled else "0"),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "business_id": business_id,
        "business_name": business["trading_name"],
        "enabled": bool(enabled),
    }


def get_calendar_state(connection_factory, *, user_id: str, business_id: str):
    """Return the authorized business calendar feature state."""
    conn = connection_factory()
    try:
        business = _require_access(conn, user_id, business_id)
        enabled = _is_enabled(conn, business_id)
    finally:
        conn.close()
    return {
        "business_id": business_id,
        "business_name": business["trading_name"],
        "enabled": enabled,
    }


def create_private_block(
    connection_factory,
    *,
    user_id: str,
    business_id: str,
    start_at: str,
    end_at: str,
    title: str,
):
    """Create a private staff block using the shared provider-availability table."""
    start_dt = _parse_datetime(start_at, "start_at")
    end_dt = _parse_datetime(end_at, "end_at")
    if end_dt <= start_dt:
        raise ValueError("end_at must be after start_at.")
    clean_title = str(title or "").strip()
    if not clean_title:
        raise ValueError("title is required.")

    block_id = f"cal_{uuid.uuid4().hex[:12]}"
    conn = connection_factory()
    try:
        _require_access(conn, user_id, business_id)
        if not _is_enabled(conn, business_id):
            raise ValueError("Private calendar is disabled for this business.")
        conn.execute(
            """INSERT INTO provider_availability
               (id, business_id, block_start, block_end, reason, source)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (block_id, business_id, start_at, end_at, clean_title, PRIVATE_SOURCE),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "id": block_id,
        "business_id": business_id,
        "kind": "private_block",
        "title": clean_title,
        "start_at": start_at,
        "end_at": end_at,
    }


def update_private_block(
    connection_factory,
    *,
    user_id: str,
    business_id: str,
    block_id: str,
    start_at: str,
    end_at: str,
    title: str,
):
    """Update only a staff block belonging to the authorized business."""
    start_dt = _parse_datetime(start_at, "start_at")
    end_dt = _parse_datetime(end_at, "end_at")
    if end_dt <= start_dt:
        raise ValueError("end_at must be after start_at.")
    clean_title = str(title or "").strip()
    if not clean_title:
        raise ValueError("title is required.")

    conn = connection_factory()
    try:
        _require_access(conn, user_id, business_id)
        if not _is_enabled(conn, business_id):
            raise ValueError("Private calendar is disabled for this business.")
        cursor = conn.execute(
            """UPDATE provider_availability
               SET block_start = ?, block_end = ?, reason = ?
               WHERE id = ? AND business_id = ? AND source = ?""",
            (start_at, end_at, clean_title, block_id, business_id, PRIVATE_SOURCE),
        )
        if cursor.rowcount != 1:
            raise PermissionError("Private calendar block not found for this business.")
        conn.commit()
    finally:
        conn.close()
    return {
        "id": block_id,
        "business_id": business_id,
        "kind": "private_block",
        "title": clean_title,
        "start_at": start_at,
        "end_at": end_at,
    }


def delete_private_block(
    connection_factory, *, user_id: str, business_id: str, block_id: str
):
    """Delete only a staff block belonging to the authorized business."""
    conn = connection_factory()
    try:
        _require_access(conn, user_id, business_id)
        if not _is_enabled(conn, business_id):
            raise ValueError("Private calendar is disabled for this business.")
        cursor = conn.execute(
            "DELETE FROM provider_availability WHERE id = ? AND business_id = ? AND source = ?",
            (block_id, business_id, PRIVATE_SOURCE),
        )
        if cursor.rowcount != 1:
            raise PermissionError("Private calendar block not found for this business.")
        conn.commit()
    finally:
        conn.close()
    return {"deleted": True, "id": block_id, "business_id": business_id}


def list_private_calendar(
    connection_factory,
    *,
    user_id: str,
    business_id: str,
    window_start: str,
    window_end: str,
):
    """Return one private business calendar assembled from shared scheduling records."""
    start_dt = _parse_datetime(window_start, "window_start")
    end_dt = _parse_datetime(window_end, "window_end")
    if end_dt <= start_dt:
        raise ValueError("window_end must be after window_start.")

    conn = connection_factory()
    try:
        business = _require_access(conn, user_id, business_id)
        enabled = _is_enabled(conn, business_id)
        if not enabled:
            return {
                "business_id": business_id,
                "business_name": business["trading_name"],
                "enabled": False,
                "entries": [],
            }

        entries = []
        for row in conn.execute(
            """SELECT id, reason, block_start, block_end
               FROM provider_availability
               WHERE business_id = ? AND source = ?
                 AND block_start < ? AND block_end > ?
               ORDER BY block_start ASC""",
            (business_id, PRIVATE_SOURCE, window_end, window_start),
        ).fetchall():
            entries.append(
                {
                    "id": row["id"],
                    "kind": "private_block",
                    "title": row["reason"],
                    "start_at": row["block_start"],
                    "end_at": row["block_end"],
                    "status": "blocked",
                }
            )

        for row in conn.execute(
            """SELECT id, appointment_code, service_name, customer_name,
                      start_at, end_at, status
               FROM appointments
               WHERE business_id = ? AND start_at < ? AND end_at > ?
               ORDER BY start_at ASC""",
            (business_id, window_end, window_start),
        ).fetchall():
            entries.append(
                {
                    "id": row["id"],
                    "kind": "appointment",
                    "reference": row["appointment_code"],
                    "title": row["service_name"],
                    "customer_name": row["customer_name"],
                    "start_at": row["start_at"],
                    "end_at": row["end_at"],
                    "status": row["status"],
                }
            )

        for row in conn.execute(
            """SELECT id, request_number, request_text, customer_name,
                      requested_time, status
               FROM merchant_requests
               WHERE business_id = ? AND requested_time IS NOT NULL
                 AND requested_time >= ? AND requested_time < ?
               ORDER BY requested_time ASC""",
            (business_id, window_start, window_end),
        ).fetchall():
            entries.append(
                {
                    "id": row["id"],
                    "kind": "appointment_request",
                    "reference": row["request_number"],
                    "title": row["request_text"],
                    "customer_name": row["customer_name"],
                    "start_at": row["requested_time"],
                    "end_at": None,
                    "status": row["status"],
                }
            )

        entries.sort(key=lambda item: (item["start_at"], item["kind"], item["id"]))
    finally:
        conn.close()

    return {
        "business_id": business_id,
        "business_name": business["trading_name"],
        "enabled": True,
        "entries": entries,
    }
