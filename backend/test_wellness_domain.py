"""Characterization tests for the extracted wellness appointment domain."""

import os
import tempfile
import unittest

from backend.domains.wellness import travel_buffer_minutes
from backend.seed import seed_database
from backend.service import MavunqoService


class TestWellnessAppointmentDomain(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "wellness.db")
        seed_database(self.db_path)
        self.service = MavunqoService(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_travel_buffer_rules_remain_available_through_service(self):
        cases = (
            ("loc_puerto_plata", "loc_sosua", "in_shop", 15),
            ("loc_puerto_plata", "loc_puerto_plata", "mobile_visit", 30),
            ("loc_puerto_plata", "loc_montellano", "mobile_visit", 45),
            ("loc_puerto_plata", "loc_sosua", "mobile_visit", 60),
        )
        for origin, destination, mode, expected in cases:
            with self.subTest(origin=origin, destination=destination, mode=mode):
                self.assertEqual(
                    travel_buffer_minutes(origin, destination, mode), expected
                )
                self.assertEqual(
                    self.service.get_wellness_travel_buffer_minutes(
                        origin, destination, mode
                    ),
                    expected,
                )

    def test_booking_contract_and_persisted_record_are_unchanged(self):
        result = self.service.book_wellness_appointment(
            "biz_clara_light_spa",
            "Relaxation / Swedish Massage (60 min)",
            "Test Customer",
            "+18095550123",
            "2027-02-01T10:00",
            "2027-02-01T11:00",
            location_id="loc_montellano",
            price=3000,
            service_id="srv_cls_2",
            notes="Characterization fixture",
        )

        self.assertEqual(
            set(result),
            {
                "id",
                "appointment_code",
                "business_id",
                "start_at",
                "end_at",
                "travel_buffer_min",
                "commission_rate",
                "status",
            },
        )
        self.assertTrue(result["id"].startswith("appt_"))
        self.assertRegex(result["appointment_code"], r"^WL-[0-9A-F]{6}$")
        self.assertEqual(result["travel_buffer_min"], 45)
        self.assertEqual(result["commission_rate"], 0.10)
        self.assertEqual(result["status"], "confirmed")

        conn = self.service.get_connection()
        try:
            stored = conn.execute(
                "SELECT * FROM appointments WHERE id = ?", (result["id"],)
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(stored["business_id"], "biz_clara_light_spa")
        self.assertEqual(stored["currency"], "DOP")
        self.assertEqual(stored["price"], 3000.0)
        self.assertEqual(stored["service_id"], "srv_cls_2")
        self.assertEqual(stored["notes"], "Characterization fixture")

    def test_existing_conflict_availability_and_validation_errors_remain(self):
        self.service.book_wellness_appointment(
            "biz_clara_light_spa",
            "First appointment",
            "Customer One",
            "+18095550124",
            "2027-02-02T10:00",
            "2027-02-02T11:00",
        )
        with self.assertRaisesRegex(ValueError, "required travel buffer"):
            self.service.book_wellness_appointment(
                "biz_clara_light_spa",
                "Conflicting appointment",
                "Customer Two",
                "+18095550125",
                "2027-02-02T11:15",
                "2027-02-02T12:15",
            )

        conn = self.service.get_connection()
        try:
            conn.execute(
                """INSERT INTO provider_availability
                   (id, business_id, block_start, block_end)
                   VALUES (?, ?, ?, ?)""",
                (
                    "block_characterization",
                    "biz_clara_light_spa",
                    "2027-02-03T09:00",
                    "2027-02-03T12:00",
                ),
            )
            conn.commit()
        finally:
            conn.close()
        with self.assertRaisesRegex(ValueError, "Provider is unavailable"):
            self.service.book_wellness_appointment(
                "biz_clara_light_spa",
                "Blocked appointment",
                "Customer Three",
                "+18095550126",
                "2027-02-03T10:00",
                "2027-02-03T11:00",
            )

        with self.assertRaisesRegex(ValueError, "end_at must be after start_at"):
            self.service.book_wellness_appointment(
                "biz_clara_light_spa",
                "Invalid appointment",
                "Customer Four",
                "+18095550127",
                "2027-02-04T11:00",
                "2027-02-04T10:00",
            )


if __name__ == "__main__":
    unittest.main()
