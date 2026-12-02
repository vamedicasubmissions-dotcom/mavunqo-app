import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.ordering import get_restaurant_menu
from backend.seed import seed_database
from backend.service import MavunqoService


class TestOrderingDomainMenuRead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_ordering_domain.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

        with cls.service.get_connection() as c:
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, category_id, primary_location_id, slug, trading_name, legal_name,
                       description_en, description_es, status, requests_enabled, has_physical_location, serves_entire_area
                   ) VALUES (
                       'biz_ord_active', 'user_admin', 'cat_dining', 'loc_sosua', 'ord-test-bistro',
                       'Ordering Test Bistro', 'Ordering Test SRL', 'Active menu test', 'Prueba de menú',
                       'approved', 1, 1, 1
                   )"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, category_id, primary_location_id, slug, trading_name, legal_name,
                       description_en, description_es, status, requests_enabled, has_physical_location, serves_entire_area
                   ) VALUES (
                       'biz_ord_pending', 'user_admin', 'cat_dining', 'loc_sosua', 'ord-pending-bistro',
                       'Pending Bistro', 'Pending SRL', 'Inactive test', 'Inactivo',
                       'pending', 0, 1, 1
                   )"""
            )
            c.execute(
                """INSERT INTO menu_categories (id, business_id, name_en, name_es, sort_order)
                   VALUES ('mcat_2', 'biz_ord_active', 'Mains', 'Platos Fuertes', 2),
                          ('mcat_1', 'biz_ord_active', 'Starters', 'Entradas', 1)"""
            )
            c.execute(
                """INSERT INTO menu_items (id, business_id, category_id, name_en, name_es, price, sort_order, is_available)
                   VALUES ('mi_2', 'biz_ord_active', 'mcat_1', 'Second Starter', 'Segunda Entrada', 250.0, 2, 1),
                          ('mi_1', 'biz_ord_active', 'mcat_1', 'First Starter', 'Primera Entrada', 150.0, 1, 1),
                          ('mi_main', 'biz_ord_active', 'mcat_2', 'Grilled Fish', 'Pescado', 650.0, 1, 1),
                          ('mi_uncat', 'biz_ord_active', NULL, 'Daily Special', 'Especial del Día', 300.0, 1, 1)"""
            )
            c.execute(
                """INSERT INTO menu_modifiers (id, menu_item_id, group_name_en, group_name_es, name_en, name_es, price_delta, is_required, sort_order)
                   VALUES ('mod_2', 'mi_1', 'Sauce', 'Salsa', 'Garlic', 'Ajo', 25.0, 0, 2),
                          ('mod_1', 'mi_1', 'Sauce', 'Salsa', 'House', 'Casa', 0.0, 1, 1)"""
            )
            c.commit()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_id_and_slug_parity(self):
        by_id = self.service.get_restaurant_menu("biz_ord_active")
        by_slug = self.service.get_restaurant_menu("ord-test-bistro")
        direct = get_restaurant_menu(self.service.get_connection, "ord-test-bistro")
        self.assertEqual(by_id, by_slug)
        self.assertEqual(by_id, direct)
        self.assertEqual(by_id["business_id"], "biz_ord_active")
        self.assertEqual(by_id["business_name"], "Ordering Test Bistro")
        self.assertEqual(by_id["slug"], "ord-test-bistro")

    def test_ordered_categories_items_modifiers_and_uncategorized_fallback(self):
        menu = self.service.get_restaurant_menu("ord-test-bistro")
        cat_ids = [c["id"] for c in menu["categories"]]
        self.assertEqual(cat_ids, ["mcat_1", "mcat_2", "cat_other"])

        starters = menu["categories"][0]
        self.assertEqual([i["id"] for i in starters["items"]], ["mi_1", "mi_2"])
        self.assertEqual([m["id"] for m in starters["items"][0]["modifiers"]], ["mod_1", "mod_2"])

        other = menu["categories"][2]
        self.assertEqual(other["name_en"], "Other Items")
        self.assertEqual(other["name_es"], "Otros Platos")
        self.assertEqual(other["sort_order"], 999)
        self.assertEqual([i["id"] for i in other["items"]], ["mi_uncat"])

    def test_inactive_and_unknown_businesses_rejected(self):
        with self.assertRaises(ValueError) as ctx1:
            self.service.get_restaurant_menu("biz_ord_pending")
        self.assertEqual(str(ctx1.exception), "Restaurant not found or inactive.")

        with self.assertRaises(ValueError) as ctx2:
            self.service.get_restaurant_menu("does-not-exist-slug")
        self.assertEqual(str(ctx2.exception), "Restaurant not found or inactive.")


if __name__ == "__main__":
    unittest.main()
