"""Isolated tests for the reusable private business calendar module."""

import gc
import os
import tempfile
import unittest

from backend.domains.private_calendar import (
    create_private_block,
    delete_private_block,
    get_calendar_state,
    list_private_calendar,
    set_calendar_enabled,
    update_private_block,
)
from backend.seed import seed_database
from backend.service import MavunqoService


CLARA_ID = "biz_clara_light_spa"
CLARA_OWNER = "user_biz_clara_light_spa"
TOURS_ID = "biz_make_it_happen_tours"
TOURS_OWNER = "user_biz_make_it_happen_tours"


class TestPrivateBusinessCalendar(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "private_calendar.db")
        seed_database(self.db_path)
        self.service = MavunqoService(self.db_path)

    def tearDown(self):
        gc.collect()
        self.temp_dir.cleanup()

    def _factory(self):
        return self.service.get_connection()

    def _enable_pilot_calendars(self):
        set_calendar_enabled(
            self._factory, user_id=CLARA_OWNER, business_id=CLARA_ID, enabled=True
        )
        set_calendar_enabled(
            self._factory, user_id=TOURS_OWNER, business_id=TOURS_ID, enabled=True
        )

    def test_per_business_runtime_toggle_requires_no_code_or_schema_change(self):
        self.assertFalse(
            get_calendar_state(
                self._factory, user_id=CLARA_OWNER, business_id=CLARA_ID
            )["enabled"]
        )
        enabled = set_calendar_enabled(
            self._factory, user_id=CLARA_OWNER, business_id=CLARA_ID, enabled=True
        )
        self.assertTrue(enabled["enabled"])

        block = create_private_block(
            self._factory,
            user_id=CLARA_OWNER,
            business_id=CLARA_ID,
            start_at="2027-04-01T12:00",
            end_at="2027-04-01T13:00",
            title="Lunch and travel",
        )
        self.assertTrue(block["id"].startswith("cal_"))

        set_calendar_enabled(
            self._factory, user_id=CLARA_OWNER, business_id=CLARA_ID, enabled=False
        )
        view = list_private_calendar(
            self._factory,
            user_id=CLARA_OWNER,
            business_id=CLARA_ID,
            window_start="2027-04-01T00:00",
            window_end="2027-04-02T00:00",
        )
        self.assertFalse(view["enabled"])
        self.assertEqual(view["entries"], [])
        with self.assertRaisesRegex(ValueError, "disabled"):
            create_private_block(
                self._factory,
                user_id=CLARA_OWNER,
                business_id=CLARA_ID,
                start_at="2027-04-01T14:00",
                end_at="2027-04-01T15:00",
                title="Must not be created",
            )

    def test_spa_calendar_combines_requests_confirmed_appointments_and_blocks(self):
        self._enable_pilot_calendars()
        request = self.service.create_merchant_request(
            {
                "business_id": CLARA_ID,
                "customer": {"name": "Spa Guest", "phone": "+18095550111"},
                "request_text": "Relaxation massage request",
                "action_type": "request_appointment",
                "service_mode": "mobile_visit",
                "destination_lat": 19.78,
                "destination_lng": -70.68,
                "requested_time": "2027-04-02T10:00:00+00:00",
            }
        )
        appointment = self.service.book_wellness_appointment(
            CLARA_ID,
            "Relaxation / Swedish Massage (60 min)",
            "Confirmed Spa Guest",
            "+18095550112",
            "2027-04-02T14:00",
            "2027-04-02T15:00",
            service_id="srv_cls_2",
            price=3000,
        )
        block = create_private_block(
            self._factory,
            user_id=CLARA_OWNER,
            business_id=CLARA_ID,
            start_at="2027-04-02T17:00",
            end_at="2027-04-02T18:00",
            title="Return travel",
        )

        view = list_private_calendar(
            self._factory,
            user_id=CLARA_OWNER,
            business_id=CLARA_ID,
            window_start="2027-04-02T00:00",
            window_end="2027-04-03T00:00",
        )
        self.assertTrue(view["enabled"])
        self.assertEqual(
            {entry["kind"] for entry in view["entries"]},
            {"appointment_request", "appointment", "private_block"},
        )
        self.assertIn(request["request_number"], {e.get("reference") for e in view["entries"]})
        self.assertIn(appointment["id"], {e["id"] for e in view["entries"]})
        self.assertIn(block["id"], {e["id"] for e in view["entries"]})

    def test_tour_staff_manage_calendar_while_guest_request_stays_direct(self):
        self._enable_pilot_calendars()
        before = self.service.get_business_by_slug("make-it-happen-tours")
        request = self.service.create_merchant_request(
            {
                "business_id": TOURS_ID,
                "customer": {"name": "Tour Guest", "phone": "+18095550121"},
                "request_text": "Puerto Plata City Tour",
                "action_type": "request_appointment",
                "service_mode": "meeting_point",
                "requested_time": "2027-04-03T09:00:00+00:00",
                "agreed_price": 3600,
                "agreed_currency": "DOP",
            }
        )
        block = create_private_block(
            self._factory,
            user_id=TOURS_OWNER,
            business_id=TOURS_ID,
            start_at="2027-04-03T13:00:00+00:00",
            end_at="2027-04-03T16:00:00+00:00",
            title="Boat maintenance",
        )
        updated = update_private_block(
            self._factory,
            user_id=TOURS_OWNER,
            business_id=TOURS_ID,
            block_id=block["id"],
            start_at="2027-04-03T14:00:00+00:00",
            end_at="2027-04-03T17:00:00+00:00",
            title="Boat maintenance and briefing",
        )
        self.assertEqual(updated["title"], "Boat maintenance and briefing")

        view = list_private_calendar(
            self._factory,
            user_id=TOURS_OWNER,
            business_id=TOURS_ID,
            window_start="2027-04-03T00:00:00+00:00",
            window_end="2027-04-04T00:00:00+00:00",
        )
        self.assertEqual({e["kind"] for e in view["entries"]}, {"appointment_request", "private_block"})
        self.assertIn(request["request_number"], {e.get("reference") for e in view["entries"]})

        conn = self._factory()
        try:
            stored = conn.execute(
                "SELECT status, agreed_price, agreed_currency FROM merchant_requests WHERE id = ?",
                (request["request_id"],),
            ).fetchone()
            order_count = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE business_id = ?", (TOURS_ID,)
            ).fetchone()[0]
            appointment_count = conn.execute(
                "SELECT COUNT(*) FROM appointments WHERE business_id = ?", (TOURS_ID,)
            ).fetchone()[0]
        finally:
            conn.close()
        after = self.service.get_business_by_slug("make-it-happen-tours")
        self.assertEqual(stored["status"], "awaiting_confirmation")
        self.assertEqual(stored["agreed_price"], 3600)
        self.assertEqual(stored["agreed_currency"], "DOP")
        self.assertEqual(order_count, 0)
        self.assertEqual(appointment_count, 0)
        self.assertEqual(after["payment_modes"], before["payment_modes"])
        self.assertEqual(after["cash_only"], before["cash_only"])

        self.assertTrue(
            delete_private_block(
                self._factory,
                user_id=TOURS_OWNER,
                business_id=TOURS_ID,
                block_id=block["id"],
            )["deleted"]
        )

    def test_tenant_isolation_blocks_cross_business_reads_and_writes(self):
        self._enable_pilot_calendars()
        tours_block = create_private_block(
            self._factory,
            user_id=TOURS_OWNER,
            business_id=TOURS_ID,
            start_at="2027-04-04T08:00",
            end_at="2027-04-04T09:00",
            title="Private operator note",
        )

        with self.assertRaisesRegex(PermissionError, "access denied"):
            set_calendar_enabled(
                self._factory,
                user_id=CLARA_OWNER,
                business_id=TOURS_ID,
                enabled=False,
            )
        with self.assertRaisesRegex(PermissionError, "access denied"):
            list_private_calendar(
                self._factory,
                user_id=CLARA_OWNER,
                business_id=TOURS_ID,
                window_start="2027-04-04T00:00",
                window_end="2027-04-05T00:00",
            )
        with self.assertRaisesRegex(PermissionError, "access denied"):
            create_private_block(
                self._factory,
                user_id=CLARA_OWNER,
                business_id=TOURS_ID,
                start_at="2027-04-04T10:00",
                end_at="2027-04-04T11:00",
                title="Cross-tenant create",
            )
        with self.assertRaises(PermissionError):
            update_private_block(
                self._factory,
                user_id=CLARA_OWNER,
                business_id=CLARA_ID,
                block_id=tours_block["id"],
                start_at="2027-04-04T10:00",
                end_at="2027-04-04T11:00",
                title="Cross-tenant update",
            )
        with self.assertRaises(PermissionError):
            delete_private_block(
                self._factory,
                user_id=CLARA_OWNER,
                business_id=CLARA_ID,
                block_id=tours_block["id"],
            )

    def test_directory_and_referral_interest_flows_remain_unchanged(self):
        self._enable_pilot_calendars()
        businesses = self.service.search_businesses()
        slugs = {business["slug"] for business in businesses}
        self.assertIn("clara-light-spa", slugs)
        self.assertIn("make-it-happen-tours", slugs)

        before = self.service.get_business_interest_count(TOURS_ID)
        result = self.service.register_business_interest(
            TOURS_ID,
            "+18095550131",
            customer_name="Referral Guest",
            interest_note="Interested in a private tour",
            source_url="/b/make-it-happen-tours",
        )
        self.assertTrue(result["success"])
        self.assertEqual(self.service.get_business_interest_count(TOURS_ID), before + 1)


if __name__ == "__main__":
    unittest.main()
