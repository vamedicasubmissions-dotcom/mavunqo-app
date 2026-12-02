"""Public directory metadata read domain.

This module owns read-only categories/locations metadata queries and search
input normalization while `MavunqoService` retains public search SQL and
method contracts.
"""

from typing import Optional


def normalize_search_filters(
    q: Optional[str] = "",
    category_id: Optional[str] = "",
    location_id: Optional[str] = "",
) -> tuple[str, str, str]:
    """Normalize directory search query (lowercased/trimmed) and filter IDs (trimmed)."""
    clean_q = (q or "").strip().lower()
    clean_category_id = (category_id or "").strip()
    clean_location_id = (location_id or "").strip()
    return clean_q, clean_category_id, clean_location_id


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
