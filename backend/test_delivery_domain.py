import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.delivery import (
    evaluate_delivery_availability,
    get_dispatcher_queue as domain_get_dispatcher_queue,
)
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


class TestDispatcherQueueReads(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.test_db = os.path.join(self._tmpdir.name, "test_dispatcher_queue.db")
        conn = init_db(self.test_db)
        conn.close()
        self.service = MavunqoService(self.test_db)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_dispatcher_queue_filters_joins_ordering_and_empty(self):
        self.assertEqual(self.service.get_dispatcher_queue(), {"orders": [], "drivers": []})
        self.assertEqual(
            domain_get_dispatcher_queue(self.service.get_connection),
            {"orders": [], "drivers": []},
        )

        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_dq', 'dq@example.com', 'hash', 'DQ Owner', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_dq', 'food', 'Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_dq', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, trading_name, slug, category_id, primary_location_id,
                       description_en, description_es, address, pickup_pin_lat, pickup_pin_lng, pickup_pin_note, status
                   )
                   VALUES (
                       'biz_dq', 'usr_dq', 'DQ Bistro', 'dq-bistro', 'cat_dq', 'loc_dq',
                       'En', 'Es', 'Calle Alejo 1', 19.75, -70.51, 'Side gate', 'approved'
                   )"""
            )
            c.execute(
                """INSERT INTO drivers (id, full_name, phone, location_id, status, pin_code)
                   VALUES ('drv_z', 'Zorro Driver', '809-111-2222', 'loc_dq', 'online', '9876'),
                          ('drv_a', 'Ana Driver', '809-333-4444', 'loc_dq', 'on_delivery', '4321')"""
            )
            c.execute(
                """INSERT INTO orders (
                       id, order_number, business_id, customer_name, customer_phone,
                       fulfillment_type, status, subtotal, total, status_token, status_token_expires_at, created_at
                   )
                   VALUES
                   ('ord_2', 'ORD-2', 'biz_dq', 'Cust 2', '809-000-0002', 'delivery', 'ready', 500, 550, 'tok_2', '2026-12-31 00:00:00', '2026-01-02 10:00:00'),
                   ('ord_1', 'ORD-1', 'biz_dq', 'Cust 1', '809-000-0001', 'delivery', 'accepted', 400, 450, 'tok_1', '2026-12-31 00:00:00', '2026-01-01 10:00:00'),
                   ('ord_3', 'ORD-3', 'biz_dq', 'Cust 3', '809-000-0003', 'delivery', 'in_kitchen', 600, 650, 'tok_3', '2026-12-31 00:00:00', '2026-01-03 10:00:00'),
                   ('ord_pickup', 'ORD-P', 'biz_dq', 'Cust P', '809-000-0004', 'pickup', 'ready', 300, 300, 'tok_p', '2026-12-31 00:00:00', '2026-01-01 08:00:00'),
                   ('ord_pending', 'ORD-W', 'biz_dq', 'Cust W', '809-000-0005', 'delivery', 'pending', 300, 350, 'tok_w', '2026-12-31 00:00:00', '2026-01-01 09:00:00'),
                   ('ord_done', 'ORD-D', 'biz_dq', 'Cust D', '809-000-0006', 'delivery', 'completed', 300, 350, 'tok_d', '2026-12-31 00:00:00', '2026-01-01 07:00:00')"""
            )
            c.execute(
                """INSERT INTO delivery_dispatches (id, order_id, driver_id, status)
                   VALUES ('disp_2', 'ord_2', 'drv_a', 'dispatched')"""
            )
            c.commit()

        queue = self.service.get_dispatcher_queue()
        self.assertEqual(queue, domain_get_dispatcher_queue(self.service.get_connection))

        self.assertEqual([o["id"] for o in queue["orders"]], ["ord_1", "ord_2", "ord_3"])
        self.assertEqual([d["id"] for d in queue["drivers"]], ["drv_a", "drv_z"])

        unassigned = queue["orders"][0]
        self.assertIsNone(unassigned["driver_id"])
        self.assertIsNone(unassigned["dispatch_status"])
        self.assertIsNone(unassigned["driver_name"])
        self.assertEqual(unassigned["business_name"], "DQ Bistro")
        self.assertEqual(unassigned["business_address"], "Calle Alejo 1")
        self.assertEqual(unassigned["pickup_pin_note"], "Side gate")

        assigned = queue["orders"][1]
        self.assertEqual(assigned["driver_id"], "drv_a")
        self.assertEqual(assigned["dispatch_status"], "dispatched")
        self.assertEqual(assigned["driver_name"], "Ana Driver")

        expected_driver_fields = {
            "id",
            "full_name",
            "phone",
            "vehicle_type",
            "status",
            "max_concurrent_orders",
            "location_id",
            "created_at",
            "updated_at",
        }
        for drv in queue["drivers"]:
            self.assertEqual(set(drv.keys()), expected_driver_fields)
            self.assertNotIn("pin_code", drv)
            self.assertNotIn("pin", drv)
            self.assertNotIn("password", drv)
            self.assertNotIn("password_hash", drv)


if __name__ == "__main__":
    unittest.main()
