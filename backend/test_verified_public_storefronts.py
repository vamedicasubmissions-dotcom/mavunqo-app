"""Regression tests for verified public storefront production seeding."""

import os
import tempfile
import unittest
import gc

from backend.db import get_connection
from backend.seed import (
    UNVERIFIED_SEED_BUSINESS_IDS,
    VERIFIED_PUBLIC_SEED_BUSINESS_IDS,
    seed_database,
)
from backend.service import MavunqoService


class TestVerifiedPublicStorefronts(unittest.TestCase):
    def test_fresh_production_seed_contains_only_verified_public_storefronts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "fresh.db")
            seed_database(db_path)
            conn = get_connection(db_path)
            try:
                businesses = conn.execute(
                    "SELECT id, status, requests_enabled FROM businesses ORDER BY id"
                ).fetchall()
                prospect_notes = conn.execute(
                    "SELECT notes FROM outreach_leads"
                ).fetchall()
            finally:
                conn.close()

            self.assertEqual(
                {row["id"] for row in businesses}, VERIFIED_PUBLIC_SEED_BUSINESS_IDS
            )
            self.assertTrue(all(row["status"] == "approved" for row in businesses))
            self.assertTrue(all(row["requests_enabled"] == 1 for row in businesses))
            self.assertTrue(prospect_notes)
            self.assertTrue(
                all("not an approved Mavunqo partner" in row["notes"] for row in prospect_notes)
            )

    def test_explicit_test_seed_retains_unverified_fixtures(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "fixtures.db")
            seed_database(db_path, include_unverified_test_fixtures=True)
            conn = get_connection(db_path)
            try:
                fixture_ids = {
                    row["id"]
                    for row in conn.execute(
                        "SELECT id FROM businesses WHERE id IN ({})".format(
                            ",".join("?" for _ in UNVERIFIED_SEED_BUSINESS_IDS)
                        ),
                        sorted(UNVERIFIED_SEED_BUSINESS_IDS),
                    ).fetchall()
                }
            finally:
                conn.close()
            self.assertEqual(fixture_ids, UNVERIFIED_SEED_BUSINESS_IDS)

    def test_reseed_suspends_legacy_demo_and_preserves_history(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "legacy.db")
            seed_database(db_path, include_unverified_test_fixtures=True)
            conn = get_connection(db_path)
            try:
                conn.execute(
                    """INSERT INTO orders (
                           id, order_number, business_id, customer_name,
                           customer_phone, subtotal, total, payment_method,
                           status_token, status_token_expires_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        "ord_unverified_history",
                        "MVQ-UNVERIFIED-HISTORY",
                        "biz_el_batey_bistro",
                        "Historical Customer",
                        "+18095550000",
                        100.0,
                        100.0,
                        "cash",
                        "tok_unverified_history",
                        "2099-01-01T00:00:00+00:00",
                    ),
                )
                conn.commit()
            finally:
                conn.close()

            seed_database(db_path)
            conn = get_connection(db_path)
            service = MavunqoService(db_path)
            try:
                demo = conn.execute(
                    """SELECT status, requests_enabled, rejection_reason
                       FROM businesses WHERE id = 'biz_el_batey_bistro'"""
                ).fetchone()
                historical_order = conn.execute(
                    "SELECT id FROM orders WHERE id = 'ord_unverified_history'"
                ).fetchone()
            finally:
                conn.close()

            self.assertEqual((demo["status"], demo["requests_enabled"]), ("suspended", 0))
            self.assertIn("outreach prospect only", demo["rejection_reason"])
            self.assertIsNotNone(historical_order)
            self.assertIsNone(service.get_business_by_slug("el-batey-bistro"))
            self.assertFalse(
                any(row["id"] == "biz_el_batey_bistro" for row in service.search_businesses())
            )
            del service
            gc.collect()


if __name__ == "__main__":
    unittest.main()
