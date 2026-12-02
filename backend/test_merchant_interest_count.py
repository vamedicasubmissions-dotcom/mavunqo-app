import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.merchant_requests import get_business_interest_count
from backend.service import MavunqoService


class TestMerchantInterestCount(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.test_db = os.path.join(self._tmpdir.name, "test_merchant_interest_count.db")
        conn = init_db(self.test_db)
        conn.close()
        self.service = MavunqoService(self.test_db)

        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, full_name, email, password_hash, role)
                   VALUES ('int_owner', 'Interest Owner', 'int@example.com', 'hash', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_int', 'int-cat', 'Interest Cat', 'Cat Interes', 'tag', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_int', 'Sosua Int', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, category_id, primary_location_id, slug, trading_name, legal_name,
                       description_en, description_es, status, requests_enabled, has_physical_location, serves_entire_area
                   ) VALUES
                       ('biz_int_a', 'int_owner', 'cat_int', 'loc_int', 'biz-int-a',
                        'Biz Int A', 'Biz Int A SRL', 'Desc', 'Desc', 'approved', 0, 1, 1),
                       ('biz_int_b', 'int_owner', 'cat_int', 'loc_int', 'biz-int-b',
                        'Biz Int B', 'Biz Int B SRL', 'Desc', 'Desc', 'approved', 0, 1, 1),
                       ('biz_int_empty', 'int_owner', 'cat_int', 'loc_int', 'biz-int-empty',
                        'Biz Int Empty', 'Biz Int Empty SRL', 'Desc', 'Desc', 'approved', 0, 1, 1)"""
            )
            c.execute(
                """INSERT INTO merchant_interest (id, business_id, customer_name, customer_contact, interest_note)
                   VALUES ('mi_1', 'biz_int_a', 'Ana', '+18090000001', 'Want menu'),
                          ('mi_2', 'biz_int_a', 'Luis', '+18090000002', 'Open yet?'),
                          ('mi_3', 'biz_int_b', 'Maria', '+18090000003', 'Quote please')"""
            )
            c.commit()

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_zero_for_empty_and_unknown_businesses(self):
        empty_count = self.service.get_business_interest_count("biz_int_empty")
        unknown_count = self.service.get_business_interest_count("does_not_exist_biz")

        self.assertIs(type(empty_count), int)
        self.assertEqual(empty_count, 0)
        self.assertIs(type(unknown_count), int)
        self.assertEqual(unknown_count, 0)
        self.assertEqual(get_business_interest_count(self.service.get_connection, "does_not_exist_biz"), 0)

    def test_tenant_scoped_counts_and_facade_parity(self):
        count_a = self.service.get_business_interest_count("biz_int_a")
        count_b = self.service.get_business_interest_count("biz_int_b")

        self.assertEqual(count_a, 2)
        self.assertEqual(count_b, 1)
        self.assertEqual(get_business_interest_count(self.service.get_connection, "biz_int_a"), 2)
        self.assertEqual(get_business_interest_count(self.service.get_connection, "biz_int_b"), 1)


if __name__ == "__main__":
    unittest.main()
