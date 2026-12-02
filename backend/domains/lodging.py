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
