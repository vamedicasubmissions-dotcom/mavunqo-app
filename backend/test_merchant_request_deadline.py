import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from backend.db import init_db
from backend.domains.merchant_requests import calculate_request_deadline
from backend.seed import seed_database
from backend.service import MavunqoService


class TestMerchantRequestDeadlineRules(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)

    def test_immediate_action_and_dining_category_precedence(self):
        sooner = self.now + timedelta(minutes=5)
        for action in ("request_order", "immediate_order"):
            deadline = calculate_request_deadline(
                {"category_slug": "auto-services"},
                action,
                requested_time=sooner,
                now_utc=self.now,
            )
            self.assertEqual(deadline, self.now + timedelta(minutes=15))

        dining_deadline = calculate_request_deadline(
            {"category_slug": "dining-food"},
            "request_appointment",
            requested_time=sooner,
            now_utc=self.now,
        )
        self.assertEqual(dining_deadline, self.now + timedelta(minutes=15))

    def test_default_two_hours_when_no_requested_time(self):
        deadline = calculate_request_deadline(
            {"category_slug": "massage-wellness"},
            "request_appointment",
            requested_time=None,
            now_utc=self.now,
        )
        self.assertEqual(deadline, self.now + timedelta(hours=2))

    def test_strict_bounds_ignore_past_exact_now_exact_two_hours_and_after_two_hours(self):
        two_hours = self.now + timedelta(hours=2)
        candidates = (
            self.now - timedelta(minutes=10),
            self.now,
            two_hours,
            two_hours + timedelta(minutes=1),
        )
        for candidate in candidates:
            deadline = calculate_request_deadline(
                {"category_slug": "massage-wellness"},
                "request_appointment",
                requested_time=candidate,
                now_utc=self.now,
            )
            self.assertEqual(deadline, two_hours)

    def test_naive_utc_and_aware_offset_scheduling_within_window(self):
        # Naive datetime is treated as UTC
        naive_soon = datetime(2026, 12, 2, 12, 45, 0)
        deadline_naive = calculate_request_deadline(
            {"category_slug": "tours-activities"},
            "request_quote",
            requested_time=naive_soon,
            now_utc=self.now,
        )
        self.assertEqual(deadline_naive, naive_soon.replace(tzinfo=timezone.utc))
        self.assertEqual(deadline_naive.tzinfo, timezone.utc)

        # Aware datetime with non-UTC offset (UTC-4 -> 08:30 local == 12:30 UTC)
        ast_tz = timezone(timedelta(hours=-4))
        aware_soon = datetime(2026, 12, 2, 8, 30, 0, tzinfo=ast_tz)
        deadline_aware = calculate_request_deadline(
            {"category_slug": "tours-activities"},
            "request_quote",
            requested_time=aware_soon,
            now_utc=self.now,
        )
        self.assertEqual(deadline_aware, aware_soon)
        self.assertEqual(deadline_aware.utcoffset(), timedelta(hours=-4))


class TestMerchantRequestDeadlineServiceFacade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_merchant_req_deadline.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_service_facade_signature_and_utc_output(self):
        before = datetime.now(timezone.utc)
        res_immediate = self.service.calculate_request_deadline(
            {"category_slug": "dining-food"},
            "request_appointment",
        )
        after = datetime.now(timezone.utc)
        self.assertGreaterEqual(res_immediate, before + timedelta(minutes=15))
        self.assertLessEqual(res_immediate, after + timedelta(minutes=15))


if __name__ == "__main__":
    unittest.main()
