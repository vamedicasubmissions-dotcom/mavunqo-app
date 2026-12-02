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
