"""Public directory metadata read domain.

This module owns read-only categories/locations metadata queries and search
input normalization while `MavunqoService` retains public search SQL and
method contracts.
"""

from typing import Any, Optional, Sequence
import uuid

from .business_hours import parse_storefront_hours

LOCATION_ALIAS_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("montellano",), "loc_montellano"),
    (("sosua",), "loc_sosua"),
    (("cabarete",), "loc_cabarete"),
    (("puerto", "plata"), "loc_puerto_plata"),
)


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


def resolve_location_alias(location_id: str) -> str:
    """Resolve known location search aliases to canonical location IDs."""
    lowered = location_id.lower()
    for tokens, mapped_id in LOCATION_ALIAS_RULES:
        if any(token in lowered for token in tokens):
            return mapped_id
    return location_id


def build_search_query(
    q: str = "",
    category_id: str = "",
    location_id: str = "",
) -> tuple[str, list[Any]]:
    """Build parameterized SQL and bindings for approved public directory search."""
    sql = """
            SELECT DISTINCT b.id, b.trading_name, b.slug, b.category_id, b.primary_location_id,
                   b.description_en, b.description_es, b.has_physical_location, b.address,
                   b.serves_entire_area, b.website_url, b.whatsapp, b.phone, b.public_email,
                   b.logo_url, b.cover_image_url, b.power_backup_type,
                   c.name_en AS category_name_en, c.name_es AS category_name_es, c.slug AS category_slug,
                   l.name AS location_name, l.status AS location_status
            FROM businesses b
            JOIN categories c ON b.category_id = c.id
            JOIN locations l ON b.primary_location_id = l.id
            LEFT JOIN business_service_areas bsa ON b.id = bsa.business_id
            LEFT JOIN services s ON b.id = s.business_id
            WHERE b.status = 'approved'
        """
    params: list[Any] = []

    if category_id:
        sql += " AND (b.category_id = ? OR c.slug = ?)"
        params.extend([category_id, category_id])

    if location_id:
        loc_match = resolve_location_alias(location_id)

        sql += """ AND (
                b.primary_location_id = ? OR
                l.name LIKE ? OR
                LOWER(l.search_aliases) LIKE ?
            )"""
        params.extend([loc_match, f"%{location_id}%", f"%{location_id.lower()}%"])

    if q:
        sql += """ AND (
                LOWER(b.trading_name) LIKE ? OR
                LOWER(b.description_en) LIKE ? OR
                LOWER(b.description_es) LIKE ? OR
                LOWER(s.name_en) LIKE ? OR
                LOWER(s.name_es) LIKE ? OR
                LOWER(s.description_en) LIKE ? OR
                LOWER(s.description_es) LIKE ? OR
                LOWER(c.name_en) LIKE ? OR
                LOWER(c.name_es) LIKE ? OR
                LOWER(c.search_aliases) LIKE ? OR
                LOWER(l.name) LIKE ? OR
                LOWER(l.search_aliases) LIKE ?
            )"""
        pattern = f"%{q}%"
        params.extend([pattern] * 12)

    sql += " ORDER BY b.trading_name ASC"
    return sql, params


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


def fetch_search_results(connection_factory, sql: str, params: Sequence[Any]) -> list[dict]:
    """Execute a directory search query and attach services_summary and service_areas."""
    conn = connection_factory()
    try:
        rows = conn.execute(sql, params).fetchall()
        results = []
        for r in rows:
            item = dict(r)
            s_rows = conn.execute(
                "SELECT name_en, name_es, price, currency, display_price FROM services WHERE business_id = ? ORDER BY sort_order ASC LIMIT 4",
                (item["id"],),
            ).fetchall()
            item["services_summary"] = [dict(sr) for sr in s_rows]

            sa_rows = conn.execute(
                """SELECT l.name FROM business_service_areas bsa
                   JOIN locations l ON bsa.location_id = l.id
                   WHERE bsa.business_id = ?""",
                (item["id"],),
            ).fetchall()
            item["service_areas"] = [sar["name"] for sar in sa_rows]
            results.append(item)
        return results
    finally:
        conn.close()


def record_search_event(
    connection_factory,
    q: str,
    category_id: str,
    location_id: str,
    results_count: int,
) -> str:
    """Resolve optional metadata IDs and persist an aggregate search_events row."""
    conn = connection_factory()
    try:
        valid_loc = None
        if location_id:
            loc_check = conn.execute(
                "SELECT id FROM locations WHERE id = ? OR name LIKE ? OR search_aliases LIKE ?",
                (location_id, f"%{location_id}%", f"%{location_id}%"),
            ).fetchone()
            if loc_check:
                valid_loc = loc_check["id"]

        valid_cat = None
        if category_id:
            cat_check = conn.execute(
                "SELECT id FROM categories WHERE id = ? OR slug = ?",
                (category_id, category_id),
            ).fetchone()
            if cat_check:
                valid_cat = cat_check["id"]

        event_id = str(uuid.uuid4())
        conn.execute(
            """INSERT INTO search_events (id, query_text, category_id, location_id, results_count)
               VALUES (?, ?, ?, ?, ?)""",
            (event_id, q if q else None, valid_cat, valid_loc, results_count),
        )
        conn.commit()
        return event_id
    finally:
        conn.close()


def fetch_storefront_children(conn, business_id: str) -> tuple[list[dict], list[dict]]:
    """Fetch ordered services and service areas for a storefront using the caller's connection."""
    s_rows = conn.execute(
        "SELECT * FROM services WHERE business_id = ? ORDER BY sort_order ASC",
        (business_id,),
    ).fetchall()
    services = [dict(sr) for sr in s_rows]

    sa_rows = conn.execute(
        """SELECT l.id, l.name FROM business_service_areas bsa
           JOIN locations l ON bsa.location_id = l.id
           WHERE bsa.business_id = ?""",
        (business_id,),
    ).fetchall()
    service_areas = [dict(sar) for sar in sa_rows]
    return services, service_areas


def fetch_storefront_business_row(
    conn,
    slug: str,
    require_approved: bool = True,
) -> Optional[dict]:
    """Fetch a single storefront business row by slug using the caller's connection."""
    sql = """
        SELECT b.*, c.name_en AS category_name_en, c.name_es AS category_name_es, c.slug AS category_slug,
               l.name AS location_name, l.status AS location_status
        FROM businesses b
        JOIN categories c ON b.category_id = c.id
        JOIN locations l ON b.primary_location_id = l.id
        WHERE b.slug = ?
    """
    if require_approved:
        sql += " AND b.status = 'approved'"
    row = conn.execute(sql, (slug,)).fetchone()
    if not row:
        return None
    return dict(row)


PRIVATE_STOREFRONT_FIELDS = ("legal_name", "rnc_tax_id", "rejection_reason", "approved_by")


def get_business_by_slug(
    connection_factory,
    slug: str,
    require_approved: bool = True,
) -> Optional[dict]:
    """Fetch and assemble a storefront business by slug using a single connection."""
    conn = connection_factory()
    try:
        biz = fetch_storefront_business_row(conn, slug, require_approved=require_approved)
        if not biz:
            return None

        biz["services"], biz["service_areas"] = fetch_storefront_children(conn, biz["id"])
        biz["hours"] = parse_storefront_hours(biz.get("hours_json"))

        if require_approved:
            for field in PRIVATE_STOREFRONT_FIELDS:
                biz.pop(field, None)

        return biz
    finally:
        conn.close()


def search_businesses(
    connection_factory,
    q: str = "",
    category_id: str = "",
    location_id: str = "",
    lang: str = "en",
) -> list[dict]:
    """Normalize filters, query approved directory listings, and record one search event."""
    del lang  # Preserved on signature for compatibility with service facade.
    q, category_id, location_id = normalize_search_filters(q, category_id, location_id)
    sql, params = build_search_query(q, category_id, location_id)
    results = fetch_search_results(connection_factory, sql, params)
    record_search_event(connection_factory, q, category_id, location_id, len(results))
    return results
