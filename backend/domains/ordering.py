"""Public restaurant-menu read domain.

This module owns read-only restaurant menu assembly while the shared service
continues to expose the application's stable public method contracts.
"""


def get_restaurant_menu(connection_factory, business_id_or_slug: str) -> dict:
    """Return the structured menu for an approved restaurant by ID or slug."""
    conn = connection_factory()
    try:
        biz = conn.execute(
            "SELECT id, trading_name, slug, status FROM businesses WHERE id = ? OR slug = ?",
            (business_id_or_slug, business_id_or_slug),
        ).fetchone()
        if not biz or biz["status"] != "approved":
            raise ValueError("Restaurant not found or inactive.")

        biz_id = biz["id"]
        cat_rows = conn.execute(
            "SELECT id, name_en, name_es, sort_order FROM menu_categories WHERE business_id = ? ORDER BY sort_order ASC",
            (biz_id,),
        ).fetchall()
        categories = [dict(c) for c in cat_rows]

        item_rows = conn.execute(
            """SELECT id, category_id, name_en, name_es, description_en, description_es,
                      price, currency, image_url, is_available, sort_order
               FROM menu_items
               WHERE business_id = ?
               ORDER BY sort_order ASC""",
            (biz_id,),
        ).fetchall()

        item_ids = [r["id"] for r in item_rows]
        modifiers_by_item = {}
        if item_ids:
            placeholders = ",".join("?" for _ in item_ids)
            mod_rows = conn.execute(
                f"""SELECT id, menu_item_id, group_name_en, group_name_es,
                           name_en, name_es, price_delta, currency, is_required, sort_order
                    FROM menu_modifiers
                    WHERE menu_item_id IN ({placeholders})
                    ORDER BY sort_order ASC""",
                item_ids,
            ).fetchall()
            for m in mod_rows:
                m_dict = dict(m)
                modifiers_by_item.setdefault(m_dict["menu_item_id"], []).append(m_dict)

        items_by_cat = {}
        uncategorized = []
        for r in item_rows:
            item_dict = dict(r)
            item_dict["modifiers"] = modifiers_by_item.get(item_dict["id"], [])
            cat_id = item_dict.get("category_id")
            if cat_id:
                items_by_cat.setdefault(cat_id, []).append(item_dict)
            else:
                uncategorized.append(item_dict)

        menu_structure = []
        for c in categories:
            c["items"] = items_by_cat.get(c["id"], [])
            menu_structure.append(c)

        if uncategorized:
            menu_structure.append(
                {
                    "id": "cat_other",
                    "name_en": "Other Items",
                    "name_es": "Otros Platos",
                    "sort_order": 999,
                    "items": uncategorized,
                }
            )

        return {
            "business_id": biz_id,
            "business_name": biz["trading_name"],
            "slug": biz["slug"],
            "categories": menu_structure,
        }
    finally:
        conn.close()


def get_merchant_orders(connection_factory, business_id: str, status_filter: str = "") -> list[dict]:
    """Return newest-first merchant orders with nested items for an authorized business."""
    sql = """SELECT id, order_number, customer_name, customer_phone, customer_email,
                    order_origin, fulfillment_type, delivery_address, customer_notes,
                    status, subtotal, delivery_fee, total, currency, payment_method,
                    cash_received, cash_reconciled, estimated_ready_at,
                    created_at, updated_at
             FROM orders
             WHERE business_id = ?"""
    params = [business_id]
    if status_filter:
        sql += " AND status = ?"
        params.append(status_filter)
    sql += " ORDER BY created_at DESC"

    conn = connection_factory()
    try:
        order_rows = conn.execute(sql, params).fetchall()
        orders = []
        for o in order_rows:
            od = dict(o)
            items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (od["id"],)).fetchall()
            od["items"] = [dict(it) for it in items]
            orders.append(od)
        return orders
    finally:
        conn.close()


def get_merchant_catalog_items(connection_factory, business_id: str) -> list[dict]:
    """Return merchant menu items with optional category_name for an authorized business."""
    conn = connection_factory()
    try:
        rows = conn.execute(
            """SELECT mi.*, mc.name_en AS category_name
               FROM menu_items mi
               LEFT JOIN menu_categories mc ON mi.category_id = mc.id
               WHERE mi.business_id = ?
               ORDER BY mi.sort_order ASC, mi.name_en ASC""",
            (business_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
