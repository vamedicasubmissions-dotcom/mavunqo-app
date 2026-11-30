"""Regression coverage for private insurance partnership prospects."""

import os
import tempfile
import unittest
import gc

from backend.db import get_connection
from backend.seed import seed_database
from backend.service import MavunqoService


class TestInsuranceOutreachLeads(unittest.TestCase):
    def test_insurers_are_private_rep_assigned_leads_only(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "insurance-leads.db")
            seed_database(db_path)
            conn = get_connection(db_path)
            try:
                leads = conn.execute(
                    """SELECT id, status, assigned_to, notes
                       FROM outreach_leads
                       WHERE category = 'Insurance & Visitor Services'
                       ORDER BY id"""
                ).fetchall()
                public_matches = conn.execute(
                    """SELECT id FROM businesses
                       WHERE lower(trading_name) LIKE '%seguro%'
                          OR lower(trading_name) LIKE '%humano%'"""
                ).fetchall()
            finally:
                conn.close()

            self.assertEqual(len(leads), 3)
            self.assertTrue(all(row["status"] == "new" for row in leads))
            self.assertTrue(all(row["assigned_to"] in {"user_staff_1", "user_staff_2"} for row in leads))
            self.assertTrue(all("SIS-authorized insurer" in row["notes"] for row in leads))
            self.assertTrue(all("do not publish" in row["notes"] for row in leads))
            self.assertEqual(public_matches, [])

            service = MavunqoService(db_path)
            staff_1_ids = {row["id"] for row in service.list_outreach_leads("user_staff_1")}
            staff_2_ids = {row["id"] for row in service.list_outreach_leads("user_staff_2")}
            self.assertIn("lead_insurance_seguros_reservas", staff_1_ids)
            self.assertIn("lead_insurance_humano", staff_1_ids)
            self.assertIn("lead_insurance_seguros_universal", staff_2_ids)
            self.assertNotIn("lead_insurance_seguros_universal", staff_1_ids)
            del service
            gc.collect()


if __name__ == "__main__":
    unittest.main()
