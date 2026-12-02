"""Merchant and admin business-listing read domain.

This module owns merchant-scoped and admin-listing read queries while
`MavunqoService` retains authorization guards, write flows, and public method
contracts.
"""

from typing import Optional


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


def get_admin_applications(connection_factory, status: Optional[str] = None) -> list[dict]:
    """Return business applications for admin review, optionally filtered by status."""
    conn = connection_factory()
    try:
        sql = """
            SELECT b.*, u.full_name AS owner_name, u.email AS owner_email,
                   c.name_en AS category_name, l.name AS location_name
            FROM businesses b
            JOIN users u ON b.owner_id = u.id
            JOIN categories c ON b.category_id = c.id
            JOIN locations l ON b.primary_location_id = l.id
        """
        params = []
        if status:
            sql += " WHERE b.status = ?"
            params.append(status)
        sql += " ORDER BY b.created_at DESC"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_business_contact_requests(connection_factory, business_id: str) -> list[dict]:
    """Return contact requests for business_id ordered newest-first."""
    conn = connection_factory()
    try:
        rows = conn.execute(
            """SELECT id, sender_name, sender_contact, message, status, created_at
               FROM contact_requests
               WHERE business_id = ?
               ORDER BY created_at DESC""",
            (business_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
