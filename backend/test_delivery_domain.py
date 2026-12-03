import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.delivery import (
    evaluate_delivery_availability,
    format_driver_active_job,
    format_driver_active_jobs,
    get_dispatcher_queue as domain_get_dispatcher_queue,
    get_driver_earnings as domain_get_driver_earnings,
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


class TestDriverActiveJobFormatting(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = os.path.join(self.tmp_dir.name, "test_driver_jobs.db")
        conn = init_db(self.db_path)
        conn.close()
        self.service = MavunqoService(self.db_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_synthetic_masking_fallbacks_stop_order_and_amount_display(self):
        formatted = format_driver_active_job(
            {
                "order_id": "ord_x",
                "order_number": "ORD-X",
                "customer_name": "Maria Rodriguez",
                "customer_phone": "809-555-9999",
                "total": 850.0,
                "currency": "DOP",
                "payment_method": "cash",
                "driver_tip": 50.0,
                "cash_due": 900.0,
                "order_status": "in_kitchen",
                "dispatch_status": "dispatched",
                "business_name": "Cabarete Grill",
                "pickup_pin_lat": None,
                "pickup_pin_lng": None,
                "pickup_pin_note": None,
                "business_address": "Main St",
                "delivery_address": "Secret Street 42",
                "destination_lat": None,
                "destination_lng": None,
                "destination_entrance_note": None,
            }
        )

        self.assertEqual(formatted["customer_display_name"], "Maria R.")
        self.assertEqual(formatted["customer_name"], "Maria R.")
        self.assertEqual(formatted["customer_phone"], "Protected (Mavunqo Dispatch)")
        self.assertEqual(
            formatted["delivery_address"],
            "Use Google Maps pin (contact via Mavunqo Dispatch)",
        )
        self.assertEqual(
            formatted["entrance_note"],
            "Use Google Maps pin (contact via Mavunqo Dispatch)",
        )

        self.assertEqual([s["stop_type"] for s in formatted["stops"]], ["pickup", "dropoff"])
        pickup, dropoff = formatted["stops"]
        self.assertEqual(pickup["title"], "1. Collect from Cabarete Grill")
        self.assertEqual(pickup["lat"], 19.755)
        self.assertEqual(pickup["lng"], -70.515)
        self.assertEqual(pickup["entrance_note"], "Storefront entrance")
        self.assertEqual(
            pickup["directions_url"],
            "https://www.google.com/maps/dir/?api=1&destination=19.755,-70.515",
        )

        self.assertEqual(dropoff["title"], "2. Deliver to Maria R.")
        self.assertEqual(dropoff["lat"], 19.758)
        self.assertEqual(dropoff["lng"], -70.510)
        self.assertEqual(
            dropoff["entrance_note"],
            "Use Google Maps pin (contact via Mavunqo Dispatch)",
        )
        self.assertEqual(dropoff["amount_due"], "900.0 DOP")
        self.assertEqual(
            dropoff["directions_url"],
            "https://www.google.com/maps/dir/?api=1&destination=19.758,-70.51",
        )

        single_name = format_driver_active_job(
            {
                "customer_name": "Carlos",
                "business_name": "Bistro",
                "pickup_pin_lat": 19.8,
                "pickup_pin_lng": -70.4,
                "pickup_pin_note": "Back alley",
                "destination_lat": 19.9,
                "destination_lng": -70.3,
                "destination_entrance_note": "Blue gate",
                "cash_due": 0,
                "total": 450.0,
                "currency": "USD",
            }
        )
        self.assertEqual(single_name["customer_display_name"], "Carlos")
        self.assertEqual(single_name["stops"][0]["entrance_note"], "Back alley")
        self.assertEqual(single_name["stops"][1]["entrance_note"], "Blue gate")
        self.assertEqual(single_name["stops"][1]["amount_due"], "450.0 USD")

        blank_name = format_driver_active_job(
            {
                "customer_name": None,
                "business_name": "Bistro",
                "cash_due": None,
                "total": 100.0,
                "currency": "DOP",
            }
        )
        self.assertEqual(blank_name["customer_display_name"], "Customer")
        self.assertEqual(blank_name["stops"][1]["amount_due"], "100.0 DOP")

    def test_service_get_driver_active_jobs_compatibility(self):
        self.assertEqual(self.service.get_driver_active_jobs("drv_missing"), [])

        c = self.service.get_connection()
        try:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_dj', 'dj@example.com', 'hash', 'DJ Owner', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_dj', 'food', 'Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_dj', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, trading_name, slug, category_id, primary_location_id,
                       description_en, description_es, address, pickup_pin_lat, pickup_pin_lng, pickup_pin_note, status
                   )
                   VALUES (
                       'biz_dj', 'usr_dj', 'DJ Bistro', 'dj-bistro', 'cat_dj', 'loc_dj',
                       'En', 'Es', 'Calle Alejo 2', 19.76, -70.52, 'Kitchen window', 'approved'
                   )"""
            )
            c.execute(
                """INSERT INTO drivers (id, full_name, phone, location_id, status, pin_code)
                   VALUES ('drv_dj', 'Luis Driver', '809-777-8888', 'loc_dj', 'on_delivery', '2468')"""
            )
            c.execute(
                """INSERT INTO orders (
                       id, order_number, business_id, customer_name, customer_phone,
                       fulfillment_type, status, subtotal, total, currency, cash_due,
                       delivery_address, delivery_pin_lat, delivery_pin_lng,
                       status_token, status_token_expires_at
                   )
                   VALUES (
                       'ord_dj', 'ORD-DJ', 'biz_dj', 'Ana Lopez', '809-123-4567',
                       'delivery', 'ready', 500, 600, 'DOP', 600,
                       'Private Villa 9', 19.77, -70.50,
                       'tok_dj', '2026-12-31 00:00:00'
                   )"""
            )
            c.execute(
                """INSERT INTO delivery_dispatches (id, order_id, driver_id, status, dispatched_at)
                   VALUES ('disp_dj', 'ord_dj', 'drv_dj', 'dispatched', '2026-01-01 12:00:00')"""
            )
            c.commit()
        finally:
            c.close()

        jobs = self.service.get_driver_active_jobs("drv_dj")
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job["order_id"], "ord_dj")
        self.assertEqual(job["customer_display_name"], "Ana L.")
        self.assertEqual(job["customer_name"], "Ana L.")
        self.assertEqual(job["customer_phone"], "Protected (Mavunqo Dispatch)")
        self.assertEqual(
            job["delivery_address"],
            "Use Google Maps pin (contact via Mavunqo Dispatch)",
        )
        self.assertEqual([s["stop_type"] for s in job["stops"]], ["pickup", "dropoff"])
        self.assertEqual(job["stops"][0]["lat"], 19.76)
        self.assertEqual(job["stops"][0]["entrance_note"], "Kitchen window")
        self.assertEqual(job["stops"][1]["lat"], 19.77)
        self.assertEqual(job["stops"][1]["amount_due"], "600.0 DOP")
        self.assertEqual(format_driver_active_jobs([]), [])


class TestDriverEarningsReads(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = os.path.join(self.tmp_dir.name, "test_driver_earnings.db")
        conn = init_db(self.db_path)
        conn.close()
        self.service = MavunqoService(self.db_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_driver_earnings_filter_join_ordering_and_empty(self):
        self.assertEqual(self.service.get_driver_earnings(), [])
        self.assertEqual(domain_get_driver_earnings(self.service.get_connection), [])

        c = self.service.get_connection()
        try:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_de', 'de@example.com', 'hash', 'DE Owner', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_de', 'food', 'Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_de', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, trading_name, slug, category_id, primary_location_id,
                       description_en, description_es, address, status
                   )
                   VALUES (
                       'biz_de', 'usr_de', 'DE Bistro', 'de-bistro', 'cat_de', 'loc_de',
                       'En', 'Es', 'Calle Alejo 3', 'approved'
                   )"""
            )
            c.execute(
                """INSERT INTO drivers (id, full_name, phone, location_id, status)
                   VALUES ('drv_de1', 'Carlos Moto', '809-111-0001', 'loc_de', 'online'),
                          ('drv_de2', 'Elena Moto', '809-111-0002', 'loc_de', 'online')"""
            )
            c.execute(
                """INSERT INTO orders (
                       id, order_number, business_id, customer_name, customer_phone,
                       fulfillment_type, status, subtotal, total, status_token, status_token_expires_at
                   )
                   VALUES
                   ('ord_de1', 'ORD-DE1', 'biz_de', 'Cust A', '809-000-0011', 'delivery', 'completed', 300, 400, 'tok_de1', '2026-12-31 00:00:00'),
                   ('ord_de2', 'ORD-DE2', 'biz_de', 'Cust B', '809-000-0012', 'delivery', 'completed', 500, 600, 'tok_de2', '2026-12-31 00:00:00')"""
            )
            c.execute(
                """INSERT INTO driver_earnings (
                       id, order_id, driver_id, distance_km, base_pay, total_earned, status, created_at
                   )
                   VALUES
                   ('earn_1', 'ord_de1', 'drv_de1', 2.5, 100.0, 100.0, 'pending', '2026-01-01 10:00:00'),
                   ('earn_2', 'ord_de2', 'drv_de2', 4.0, 125.0, 125.0, 'paid', '2026-01-02 10:00:00')"""
            )
            c.commit()
        finally:
            c.close()

        all_rows = self.service.get_driver_earnings()
        self.assertEqual(all_rows, domain_get_driver_earnings(self.service.get_connection))
        self.assertEqual([r["id"] for r in all_rows], ["earn_2", "earn_1"])
        self.assertEqual(all_rows[0]["driver_name"], "Elena Moto")
        self.assertEqual(all_rows[0]["order_number"], "ORD-DE2")

        pending_rows = self.service.get_driver_earnings(status="pending")
        self.assertEqual([r["id"] for r in pending_rows], ["earn_1"])
        self.assertEqual(pending_rows[0]["driver_name"], "Carlos Moto")

        paid_rows = self.service.get_driver_earnings(status="paid")
        self.assertEqual([r["id"] for r in paid_rows], ["earn_2"])

        self.assertEqual(self.service.get_driver_earnings(status="nonexistent"), [])


if __name__ == "__main__":
    unittest.main()
