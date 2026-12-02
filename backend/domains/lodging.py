"""Public lodging-inventory read domain.

This module owns read-only lodging unit inventory lookup while the shared service
continues to expose the application's stable public method contracts.
"""


def get_lodging_units(connection_factory, business_id_or_slug: str) -> dict:
    """Return available lodging units ordered by sort_order for a business ID or slug."""
    conn = connection_factory()
    try:
        biz = conn.execute(
            "SELECT id, trading_name, slug FROM businesses WHERE id = ? OR slug = ?",
            (business_id_or_slug, business_id_or_slug),
        ).fetchone()
        if not biz:
            raise ValueError("Business not found.")

        units = conn.execute(
            """SELECT * FROM lodging_units
               WHERE business_id = ? AND is_available = 1
               ORDER BY sort_order ASC""",
            (biz["id"],),
        ).fetchall()

        return {
            "business_id": biz["id"],
            "business_name": biz["trading_name"],
            "units": [dict(u) for u in units],
        }
    finally:
        conn.close()


def get_staff_reservations(connection_factory, business_id: str) -> list[dict]:
    """Return lodging reservations joined with unit metadata for an authorized business."""
    conn = connection_factory()
    try:
        rows = conn.execute(
            """SELECT r.*, u.unit_number, u.name_en AS unit_name_en, u.unit_type
               FROM reservations r
               JOIN lodging_units u ON r.unit_id = u.id
               WHERE r.business_id = ?
               ORDER BY r.check_in_date ASC, r.created_at DESC""",
            (business_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
