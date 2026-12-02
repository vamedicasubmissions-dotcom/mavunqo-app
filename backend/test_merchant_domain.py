import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.merchants import (
    get_admin_applications as domain_get_admin_applications,
    get_owner_businesses as domain_get_owner_businesses,
)
from backend.service import MavunqoService


class TestMerchantDomain(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.test_db = os.path.join(self._tmpdir.name, "test_merchant_domain.db")
        conn = init_db(self.test_db)
        conn.close()
        self.service = MavunqoService(self.test_db)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_owner_businesses_isolation_mixed_statuses_order_joins_and_empty(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_a', 'a@example.com', 'hash', 'Owner A', 'owner'),
                          ('usr_b', 'b@example.com', 'hash', 'Owner B', 'owner'),
                          ('usr_empty', 'empty@example.com', 'hash', 'Owner Empty', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_food', 'food', 'Dining & Food', 'Comida', 'utensils', 1),
                          ('cat_spa', 'spa', 'Wellness & Spa', 'Bienestar', 'sparkles', 2)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_sosua', 'Sosua', 'Puerto Plata Province', 'active', 1, 1),
                          ('loc_cabarete', 'Cabarete', 'Puerto Plata Province', 'active', 1, 2)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, trading_name, slug, category_id, primary_location_id,
                       description_en, description_es, status, created_at
                   )
                   VALUES
                   ('biz_a_old', 'usr_a', 'Old Pending', 'old-pending', 'cat_food', 'loc_sosua', 'En', 'Es', 'pending', '2026-01-01 10:00:00'),
                   ('biz_a_mid', 'usr_a', 'Mid Rejected', 'mid-rejected', 'cat_spa', 'loc_cabarete', 'En', 'Es', 'rejected', '2026-02-01 10:00:00'),
                   ('biz_a_new', 'usr_a', 'New Approved', 'new-approved', 'cat_food', 'loc_sosua', 'En', 'Es', 'approved', '2026-03-01 10:00:00'),
                   ('biz_b_only', 'usr_b', 'Owner B Biz', 'owner-b-biz', 'cat_spa', 'loc_cabarete', 'En', 'Es', 'approved', '2026-04-01 10:00:00')"""
            )
            c.commit()

        facade_a = self.service.get_owner_businesses("usr_a")
        direct_a = domain_get_owner_businesses(self.service.get_connection, "usr_a")
        self.assertEqual(facade_a, direct_a)
        self.assertEqual([b["id"] for b in facade_a], ["biz_a_new", "biz_a_mid", "biz_a_old"])
        self.assertEqual([b["status"] for b in facade_a], ["approved", "rejected", "pending"])
        self.assertEqual(facade_a[0]["category_name"], "Dining & Food")
        self.assertEqual(facade_a[0]["location_name"], "Sosua")
        self.assertEqual(facade_a[1]["category_name"], "Wellness & Spa")
        self.assertEqual(facade_a[1]["location_name"], "Cabarete")

        facade_b = self.service.get_owner_businesses("usr_b")
        self.assertEqual([b["id"] for b in facade_b], ["biz_b_only"])

        self.assertEqual(self.service.get_owner_businesses("usr_empty"), [])
        self.assertEqual(self.service.get_owner_businesses("usr_unknown"), [])
        self.assertEqual(domain_get_owner_businesses(self.service.get_connection, "usr_unknown"), [])

    def test_admin_applications_filter_fallback_ordering_fields_and_empty(self):
        self.assertEqual(self.service.get_admin_applications(), [])
        self.assertEqual(domain_get_admin_applications(self.service.get_connection), [])

        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_adm_1', 'adm1@example.com', 'hash', 'Alice Owner', 'owner'),
                          ('usr_adm_2', 'adm2@example.com', 'hash', 'Bob Owner', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_adm', 'food', 'Dining & Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_adm', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, trading_name, slug, category_id, primary_location_id,
                       description_en, description_es, status, created_at
                   )
                   VALUES
                   ('biz_adm_1', 'usr_adm_1', 'First Pending', 'first-pending', 'cat_adm', 'loc_adm', 'En', 'Es', 'pending', '2026-01-01 09:00:00'),
                   ('biz_adm_2', 'usr_adm_2', 'Second Approved', 'second-approved', 'cat_adm', 'loc_adm', 'En', 'Es', 'approved', '2026-02-01 09:00:00'),
                   ('biz_adm_3', 'usr_adm_1', 'Third Pending', 'third-pending', 'cat_adm', 'loc_adm', 'En', 'Es', 'pending', '2026-03-01 09:00:00')"""
            )
            c.commit()

        all_apps = self.service.get_admin_applications()
        self.assertEqual(all_apps, domain_get_admin_applications(self.service.get_connection))
        self.assertEqual([a["id"] for a in all_apps], ["biz_adm_3", "biz_adm_2", "biz_adm_1"])
        self.assertEqual(self.service.get_admin_applications(""), all_apps)

        pending = self.service.get_admin_applications(status="pending")
        self.assertEqual(pending, domain_get_admin_applications(self.service.get_connection, status="pending"))
        self.assertEqual([a["id"] for a in pending], ["biz_adm_3", "biz_adm_1"])
        self.assertEqual(pending[0]["owner_name"], "Alice Owner")
        self.assertEqual(pending[0]["owner_email"], "adm1@example.com")
        self.assertEqual(pending[0]["category_name"], "Dining & Food")
        self.assertEqual(pending[0]["location_name"], "Sosua")

        approved = self.service.get_admin_applications(status="approved")
        self.assertEqual([a["id"] for a in approved], ["biz_adm_2"])
        self.assertEqual(approved[0]["owner_name"], "Bob Owner")

        self.assertEqual(self.service.get_admin_applications(status="suspended"), [])


if __name__ == "__main__":
    unittest.main()
