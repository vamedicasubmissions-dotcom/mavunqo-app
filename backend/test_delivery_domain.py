import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.delivery import evaluate_delivery_availability
from backend.seed import seed_database
from backend.service import MavunqoService


class TestDeliveryAvailabilityRules(unittest.TestCase):
    def test_override_takes_precedence_over_pause_no_drivers_and_full_capacity(self):
        available, reason = evaluate_delivery_availability(
            override_active=True,
            is_paused_manual=True,
            pause_reason="Storm pause",
            online_driver_count=0,
            active_deliveries=10,
            total_capacity=0,
        )
        self.assertTrue(available)
        self.assertEqual(reason, "Manager capacity override active")

    def test_manual_pause_custom_and_default_reason_precedence(self):
        available_custom, reason_custom = evaluate_delivery_availability(
            override_active=False,
            is_paused_manual=True,
            pause_reason="Road closure on Pedro Clisante",
            online_driver_count=0,
            active_deliveries=5,
            total_capacity=2,
        )
        self.assertFalse(available_custom)
        self.assertEqual(reason_custom, "Road closure on Pedro Clisante")

        for empty_reason in (None, ""):
            available_default, reason_default = evaluate_delivery_availability(
                override_active=False,
                is_paused_manual=True,
                pause_reason=empty_reason,
                online_driver_count=2,
                active_deliveries=0,
                total_capacity=4,
            )
            self.assertFalse(available_default)
            self.assertEqual(reason_default, "Delivery temporarily paused by operations.")

    def test_no_drivers_available(self):
        available, reason = evaluate_delivery_availability(
            override_active=False,
            is_paused_manual=False,
            pause_reason=None,
            online_driver_count=0,
            active_deliveries=0,
            total_capacity=0,
        )
        self.assertFalse(available)
        self.assertEqual(reason, "No motorcycle drivers currently available in this area.")

    def test_full_capacity_at_and_above_limit(self):
        for active in (4, 5):
            available, reason = evaluate_delivery_availability(
                override_active=False,
                is_paused_manual=False,
                pause_reason=None,
                online_driver_count=2,
                active_deliveries=active,
                total_capacity=4,
            )
            self.assertFalse(available)
            self.assertEqual(
                reason,
                "Motorcycle delivery is at maximum safe capacity. Pickup available immediately.",
            )

    def test_available_capacity(self):
        available, reason = evaluate_delivery_availability(
            override_active=False,
            is_paused_manual=False,
            pause_reason=None,
            online_driver_count=2,
            active_deliveries=3,
            total_capacity=4,
        )
        self.assertTrue(available)
        self.assertEqual(reason, "Delivery available")


class TestDeliveryCapacityServiceFacade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_delivery_domain.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_service_get_delivery_capacity_preserves_api_fields_and_override(self):
        cap = self.service.get_delivery_capacity("loc_sosua")
        expected_keys = {
            "location_id",
            "delivery_available",
            "pickup_always_available",
            "active_drivers_count",
            "active_delivery_orders",
            "total_delivery_capacity",
            "reason",
            "override_active",
            "rain_mode_active",
            "delivery_fee",
        }
        self.assertEqual(set(cap.keys()), expected_keys)
        self.assertEqual(cap["location_id"], "loc_sosua")
        self.assertTrue(cap["pickup_always_available"])


if __name__ == "__main__":
    unittest.main()
