"""Regression tests for retired production placeholder listings."""

import os
import tempfile
import unittest
import gc

from backend.db import get_connection
from backend.seed import seed_database
from backend.service import MavunqoService
from backend.test_fixtures import seed_retired_placeholder_fixtures


RETIRED_IDS = ("biz_sosua_villas", "biz_caribe_fix")


class TestRetiredPlaceholders(unittest.TestCase):
    def test_fresh_seed_omits_retired_placeholders(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "fresh.db")
            seed_database(db_path)
            conn = get_connection(db_path)
            try:
                rows = conn.execute(
                    "SELECT id FROM businesses WHERE id IN (?, ?)", RETIRED_IDS
                ).fetchall()
                montellano = conn.execute(
                    "SELECT status, requests_enabled FROM businesses WHERE id = ?",
                    ("biz_montellano_oasis_massage",),
                ).fetchone()
            finally:
                conn.close()
            self.assertEqual(rows, [])
            self.assertIsNotNone(montellano)
            self.assertEqual((montellano["status"], montellano["requests_enabled"]), ("approved", 1))

    def test_reseed_deactivates_legacy_rows_without_deleting_history(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "legacy.db")
            seed_database(db_path)
            seed_retired_placeholder_fixtures(db_path)
            conn = get_connection(db_path)
            try:
                conn.execute(
                    """INSERT INTO orders (
                           id, order_number, business_id, customer_name,
                           customer_phone, subtotal, total, payment_method,
                           status_token, status_token_expires_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        "ord_retired_history",
                        "MVQ-RETIRED-HISTORY",
                        "biz_caribe_fix",
                        "Historical Customer",
                        "+18095550000",
                        100.0,
                        100.0,
                        "cash",
                        "tok_retired_history",
                        "2099-01-01T00:00:00+00:00",
                    ),
                )
                conn.commit()
            finally:
                conn.close()

            seed_database(db_path)
            service = MavunqoService(db_path)
            conn = get_connection(db_path)
            try:
                retired = conn.execute(
                    """SELECT id, status, requests_enabled FROM businesses
                       WHERE id IN (?, ?) ORDER BY id""",
                    RETIRED_IDS,
                ).fetchall()
                historical_order = conn.execute(
                    "SELECT id FROM orders WHERE id = 'ord_retired_history'"
                ).fetchone()
                retained_services = conn.execute(
                    "SELECT COUNT(*) AS count FROM services WHERE business_id IN (?, ?)",
                    RETIRED_IDS,
                ).fetchone()["count"]
            finally:
                conn.close()

            self.assertEqual(len(retired), 2)
            self.assertTrue(all(row["status"] == "suspended" for row in retired))
            self.assertTrue(all(row["requests_enabled"] == 0 for row in retired))
            self.assertIsNotNone(historical_order)
            self.assertEqual(retained_services, 5)
            self.assertIsNone(service.get_business_by_slug("sosua-ocean-view-villas"))
            self.assertIsNone(service.get_business_by_slug("caribe-fix-auto"))
            self.assertFalse(
                any(row["id"] in RETIRED_IDS for row in service.search_businesses(q="villa"))
            )

            with self.assertRaises(ValueError):
                service.submit_contact_form(
                    "biz_sosua_villas", "Customer", "customer@example.test", "Inquiry"
                )
            with self.assertRaises(ValueError):
                service.create_merchant_request(
                    {
                        "business_id": "biz_caribe_fix",
                        "customer": {"name": "Customer", "phone": "+18095550000"},
                        "request_text": "Repair request",
                    }
                )
            with self.assertRaises(ValueError):
                service.book_wellness_appointment(
                    "biz_sosua_villas",
                    "Villa booking",
                    "Customer",
                    "+18095550000",
                    "2027-01-01T10:00",
                    "2027-01-01T11:00",
                )
            del service
            gc.collect()


if __name__ == "__main__":
    unittest.main()
