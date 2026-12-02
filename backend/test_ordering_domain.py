import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.ordering import (
    get_merchant_catalog_items,
    get_merchant_orders,
    get_restaurant_menu,
)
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


class TestOrderingDomainMerchantOrders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_ordering_merchant_orders.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

        with cls.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, full_name, email, password_hash, role)
                   VALUES ('owner_m1', 'Merchant One', 'm1@example.com', 'hash', 'owner'),
                          ('owner_m2', 'Merchant Two', 'm2@example.com', 'hash', 'owner')"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, category_id, primary_location_id, slug, trading_name, legal_name,
                       description_en, description_es, status, requests_enabled, has_physical_location, serves_entire_area
                   ) VALUES
                       ('biz_mo_1', 'owner_m1', 'cat_dining', 'loc_sosua', 'mo-bistro-1',
                        'MO Bistro 1', 'MO Bistro 1 SRL', 'Desc', 'Desc', 'approved', 1, 1, 1),
                       ('biz_mo_2', 'owner_m2', 'cat_dining', 'loc_sosua', 'mo-bistro-2',
                        'MO Bistro 2', 'MO Bistro 2 SRL', 'Desc', 'Desc', 'approved', 1, 1, 1)"""
            )
            c.execute(
                """INSERT INTO orders (
                       id, order_number, business_id, customer_name, customer_phone, customer_email,
                       order_origin, fulfillment_type, delivery_address, customer_notes,
                       status, subtotal, delivery_fee, total, currency, payment_method,
                       cash_received, cash_reconciled, estimated_ready_at,
                       status_token, status_token_expires_at, created_at, updated_at
                   ) VALUES
                       ('ord_m1_old', 'MVQ-1001', 'biz_mo_1', 'Alice', '+18091110001', 'alice@example.com',
                        'mavunqo', 'pickup', NULL, 'No onions',
                        'pending', 500.0, 0.0, 500.0, 'DOP', 'cash',
                        NULL, 0, NULL,
                        'tok_m1_old', '2026-12-31T23:59:59', '2026-12-01 10:00:00', '2026-12-01 10:00:00'),
                       ('ord_m1_new', 'MVQ-1002', 'biz_mo_1', 'Bob', '+18091110002', NULL,
                        'merchant', 'delivery', 'Calle Duarte 5', '',
                        'accepted', 800.0, 100.0, 900.0, 'DOP', 'cash',
                        NULL, 0, '2026-12-02 12:30:00',
                        'tok_m1_new', '2026-12-31T23:59:59', '2026-12-02 12:00:00', '2026-12-02 12:05:00'),
                       ('ord_m2_other', 'MVQ-2001', 'biz_mo_2', 'Carlos', '+18091110003', NULL,
                        'mavunqo', 'pickup', NULL, NULL,
                        'pending', 300.0, 0.0, 300.0, 'DOP', 'cash',
                        NULL, 0, NULL,
                        'tok_m2_other', '2026-12-31T23:59:59', '2026-12-02 13:00:00', '2026-12-02 13:00:00')"""
            )
            c.execute(
                """INSERT INTO order_items (
                       id, order_id, menu_item_id, item_name_en, item_name_es,
                       unit_price, quantity, modifiers_json, line_total
                   ) VALUES
                       ('oi_1', 'ord_m1_new', NULL, 'Grilled Chicken', 'Pollo a la Plancha',
                        400.0, 2, '[]', 800.0),
                       ('oi_2', 'ord_m1_old', NULL, 'Tostones', 'Tostones',
                        250.0, 2, '[]', 500.0)"""
            )
            c.commit()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_denied_access_for_non_owner(self):
        with self.assertRaises(PermissionError) as ctx:
            self.service.get_merchant_orders("owner_m2", "biz_mo_1")
        self.assertEqual(str(ctx.exception), "Access denied.")

    def test_cross_business_isolation_newest_first_ordering_and_shape(self):
        orders = self.service.get_merchant_orders("owner_m1", "biz_mo_1")
        direct = get_merchant_orders(self.service.get_connection, "biz_mo_1")
        self.assertEqual(orders, direct)
        self.assertEqual([o["id"] for o in orders], ["ord_m1_new", "ord_m1_old"])

        expected_keys = {
            "id",
            "order_number",
            "customer_name",
            "customer_phone",
            "customer_email",
            "order_origin",
            "fulfillment_type",
            "delivery_address",
            "customer_notes",
            "status",
            "subtotal",
            "delivery_fee",
            "total",
            "currency",
            "payment_method",
            "cash_received",
            "cash_reconciled",
            "estimated_ready_at",
            "created_at",
            "updated_at",
            "items",
        }
        self.assertEqual(set(orders[0].keys()), expected_keys)
        self.assertEqual(len(orders[0]["items"]), 1)
        self.assertEqual(orders[0]["items"][0]["id"], "oi_1")
        self.assertEqual(orders[0]["items"][0]["item_name_en"], "Grilled Chicken")

    def test_optional_status_filter(self):
        accepted = self.service.get_merchant_orders("owner_m1", "biz_mo_1", status_filter="accepted")
        self.assertEqual([o["id"] for o in accepted], ["ord_m1_new"])

        pending = self.service.get_merchant_orders("owner_m1", "biz_mo_1", status_filter="pending")
        self.assertEqual([o["id"] for o in pending], ["ord_m1_old"])


class TestOrderingDomainMerchantCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_ordering_merchant_catalog.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

        with cls.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, full_name, email, password_hash, role)
                   VALUES ('cat_owner_1', 'Catalog Owner 1', 'co1@example.com', 'hash', 'owner'),
                          ('cat_owner_2', 'Catalog Owner 2', 'co2@example.com', 'hash', 'owner')"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, category_id, primary_location_id, slug, trading_name, legal_name,
                       description_en, description_es, status, requests_enabled, has_physical_location, serves_entire_area
                   ) VALUES
                       ('biz_mc_1', 'cat_owner_1', 'cat_dining', 'loc_sosua', 'mc-bistro-1',
                        'MC Bistro 1', 'MC Bistro 1 SRL', 'Desc', 'Desc', 'approved', 1, 1, 1),
                       ('biz_mc_2', 'cat_owner_2', 'cat_dining', 'loc_sosua', 'mc-bistro-2',
                        'MC Bistro 2', 'MC Bistro 2 SRL', 'Desc', 'Desc', 'approved', 1, 1, 1),
                       ('biz_mc_empty', 'cat_owner_1', 'cat_dining', 'loc_sosua', 'mc-bistro-empty',
                        'MC Empty', 'MC Empty SRL', 'Desc', 'Desc', 'approved', 1, 1, 1)"""
            )
            c.execute(
                """INSERT INTO menu_categories (id, business_id, name_en, name_es, sort_order)
                   VALUES ('mc_cat_1', 'biz_mc_1', 'Entrees', 'Platos', 1)"""
            )
            c.execute(
                """INSERT INTO menu_items (
                       id, business_id, category_id, name_en, name_es, price, sort_order, is_available
                   ) VALUES
                       ('mc_item_z', 'biz_mc_1', 'mc_cat_1', 'Zesty Wings', 'Alitas', 350.0, 1, 1),
                       ('mc_item_a', 'biz_mc_1', 'mc_cat_1', 'Avocado Salad', 'Ensalada', 250.0, 1, 1),
                       ('mc_item_uncat', 'biz_mc_1', NULL, 'Chef Special', 'Especial', 450.0, 2, 1),
                       ('mc_item_other', 'biz_mc_2', NULL, 'Other Biz Dish', 'Otro', 200.0, 1, 1)"""
            )
            c.commit()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_denied_access_for_non_owner(self):
        with self.assertRaises(PermissionError) as ctx:
            self.service.get_merchant_catalog_items("cat_owner_2", "biz_mc_1")
        self.assertEqual(str(ctx.exception), "Access denied.")

    def test_merchant_isolation_sorting_left_join_uncategorized_and_empty(self):
        items = self.service.get_merchant_catalog_items("cat_owner_1", "biz_mc_1")
        direct = get_merchant_catalog_items(self.service.get_connection, "biz_mc_1")
        self.assertEqual(items, direct)
        self.assertEqual([i["id"] for i in items], ["mc_item_a", "mc_item_z", "mc_item_uncat"])
        self.assertEqual(items[0]["category_name"], "Entrees")
        self.assertEqual(items[1]["category_name"], "Entrees")
        self.assertIsNone(items[2]["category_id"])
        self.assertIsNone(items[2]["category_name"])

        empty_items = self.service.get_merchant_catalog_items("cat_owner_1", "biz_mc_empty")
        self.assertEqual(empty_items, [])


if __name__ == "__main__":
    unittest.main()
