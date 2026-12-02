"""Public directory metadata read domain.

This module owns read-only categories and locations metadata queries while
`MavunqoService` retains public search and method contracts.
"""


def get_categories(connection_factory) -> list[dict]:
    """Return all categories ordered by sort_order ascending."""
    conn = connection_factory()
    try:
        rows = conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_locations(connection_factory) -> list[dict]:
    """Return all locations ordered by sort_order ascending."""
    conn = connection_factory()
    try:
        rows = conn.execute("SELECT * FROM locations ORDER BY sort_order ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
