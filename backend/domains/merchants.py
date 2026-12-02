"""Merchant dashboard read domain.

This module owns merchant-scoped read queries while `MavunqoService` retains
authorization guards, write flows, and public method contracts.
"""


def get_owner_businesses(connection_factory, user_id: str) -> list[dict]:
    """Return all businesses owned by user_id ordered newest-first."""
    conn = connection_factory()
    try:
        rows = conn.execute(
            """SELECT b.*, c.name_en AS category_name, l.name AS location_name
               FROM businesses b
               JOIN categories c ON b.category_id = c.id
               JOIN locations l ON b.primary_location_id = l.id
               WHERE b.owner_id = ?
               ORDER BY b.created_at DESC""",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
