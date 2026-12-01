import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from backend.db import init_db
from backend.delivery_compensation import calculate_delivery_compensation
from backend.seed import seed_database
from backend.service import MavunqoService


class TestDriverCompensation(unittest.TestCase):
    def test_distance_tiers_rain_review_and_return_allowance(self):
        seven_km = calculate_delivery_compensation(0, 0, 7 / 111.195, 0)
        self.assertAlmostEqual(seven_km["distance_km"], 7.0, places=2)
        self.assertEqual(seven_km["base_pay"], 100.0)
        self.assertEqual(seven_km["distance_pay"], 100.0)
        self.assertEqual(seven_km["return_pay"], 0.0)
        self.assertEqual(seven_km["delivery_fee"], 200.0)
        self.assertFalse(seven_km["requires_review"])

        nine_km = calculate_delivery_compensation(0, 0, 9 / 111.195, 0, rain_pay=50)
        self.assertAlmostEqual(nine_km["distance_km"], 9.0, places=2)
        self.assertEqual(nine_km["distance_pay"], 150.0)
        self.assertEqual(nine_km["return_pay"], 25.0)
        self.assertEqual(nine_km["rain_pay"], 50.0)
        self.assertEqual(nine_km["delivery_fee"], 325.0)
        self.assertTrue(nine_km["requires_review"])
        self.assertEqual(nine_km["review_reason"], "long_trip")

        missing = calculate_delivery_compensation(None, None, None, None)
        self.assertEqual(missing["delivery_fee"], 100.0)
        self.assertFalse(missing["requires_review"])
        self.assertEqual(missing["review_reason"], "missing_delivery_pins")

    def test_review_assignment_waiting_adjustment_and_paid_ledger(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = os.path.join(tmp, "driver_comp.db")
            init_db(db_path).close()
            seed_database(db_path)
            service = MavunqoService(db_path)
            expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
            with service.get_connection() as conn:
                conn.execute(
                    """INSERT INTO orders (
                           id, order_number, business_id, customer_name, customer_phone,
                           fulfillment_type, delivery_address, status, subtotal, delivery_fee, driver_tip,
                           delivery_distance_km, delivery_base_pay, delivery_distance_pay,
                           delivery_return_pay, delivery_rain_pay, delivery_requires_review,
                           delivery_review_status, total, payment_method, status_token, status_token_expires_at
                       ) VALUES (
                           'ord_driver_pay_test', 'MVQ-DRIVER-PAY', 'biz_clara_light_spa', 'Test Customer', '8095550101',
                           'delivery', 'Test destination', 'ready', 1000, 325, 75,
                           9.0, 100, 150, 25, 50, 1, 'pending', 1400, 'cash', 'tok_driver_pay_test', ?
                       )""",
                    (expires,)
                )
                conn.commit()

            with self.assertRaisesRegex(ValueError, "distance review"):
                service.assign_delivery_driver("ord_driver_pay_test", "drv_sosua_1", "user_admin")

            review = service.review_long_delivery("ord_driver_pay_test", "user_admin", True, "Route approved")
            self.assertEqual(review["delivery_review_status"], "approved")

            assigned = service.assign_delivery_driver("ord_driver_pay_test", "drv_sosua_1", "user_admin")
            self.assertEqual(assigned["expected_driver_earnings"], 400.0)

            waiting = service.adjust_driver_waiting_pay("ord_driver_pay_test", "user_admin", 31, "Restaurant delay")
            self.assertEqual(waiting["waiting_pay"], 100.0)
            self.assertEqual(waiting["total_earned"], 500.0)

            rows = service.get_driver_earnings("pending")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["tip_amount"], 75.0)
            self.assertEqual(rows[0]["total_earned"], 500.0)

            paid = service.mark_driver_earning_paid("ord_driver_pay_test", "user_admin", "Paid in cash")
            self.assertEqual(paid["status"], "paid")
            self.assertEqual(paid["total_earned"], 500.0)
            self.assertEqual(len(service.get_driver_earnings("paid")), 1)


if __name__ == "__main__":
    unittest.main()
