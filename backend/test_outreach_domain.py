import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.outreach import (
    UNANSWERED_ESCALATION_NOTE,
    UNANSWERED_ESCALATION_THRESHOLD,
    VALID_OUTREACH_STATUSES,
    apply_unanswered_call_escalation,
    normalize_outreach_call_input,
)
from backend.seed import seed_database
from backend.service import MavunqoService


class TestOutreachInputNormalization(unittest.TestCase):
    def test_accepts_all_valid_statuses(self):
        expected = (
            "new",
            "called",
            "no_answer",
            "interested",
            "in_person",
            "callback",
            "signed_up",
            "not_interested",
        )
        self.assertEqual(VALID_OUTREACH_STATUSES, expected)
        for status in expected:
            norm_status, clean_notes, clean_followup = normalize_outreach_call_input(status)
            self.assertEqual(norm_status, status)
            self.assertEqual(clean_notes, "")
            self.assertIsNone(clean_followup)

    def test_rejects_invalid_status_with_exact_message(self):
        for bad_status in ("", "archived", "CALLED", None):
            with self.assertRaises(ValueError) as ctx:
                normalize_outreach_call_input(bad_status)
            self.assertEqual(str(ctx.exception), "Invalid outreach status.")

    def test_trims_notes_and_followup_with_blank_defaults(self):
        status, clean_notes, clean_followup = normalize_outreach_call_input(
            "callback",
            "  Call back after lunch  ",
            "  2026-12-03T14:30  ",
        )
        self.assertEqual(status, "callback")
        self.assertEqual(clean_notes, "Call back after lunch")
        self.assertEqual(clean_followup, "2026-12-03T14:30")

        for blank_notes in (None, "", "   \t\n  "):
            for blank_followup in (None, "", "   \t  "):
                _, n, f = normalize_outreach_call_input("called", blank_notes, blank_followup)
                self.assertEqual(n, "")
                self.assertIsNone(f)


class TestOutreachServiceFacadeValidationOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_outreach_domain.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_invalid_status_rejected_before_role_or_lead_lookup(self):
        with self.assertRaises(ValueError) as ctx:
            self.service.log_outreach_call("unknown_user", "unknown_lead", "invalid_status")
        self.assertEqual(str(ctx.exception), "Invalid outreach status.")


class TestOutreachUnansweredEscalation(unittest.TestCase):
    def test_below_threshold_increments_without_escalation_and_preserves_existing_lock(self):
        self.assertEqual(UNANSWERED_ESCALATION_THRESHOLD, 3)

        status1, count1, locked1, esc1, notes1 = apply_unanswered_call_escalation(
            no_answer_count=0,
            phone_locked=0,
            clean_notes="Rang 4 times",
        )
        self.assertEqual((status1, count1, locked1, esc1, notes1), ("no_answer", 1, 0, False, "Rang 4 times"))

        status2, count2, locked2, esc2, notes2 = apply_unanswered_call_escalation(
            no_answer_count=1,
            phone_locked=1,
            clean_notes="",
        )
        self.assertEqual((status2, count2, locked2, esc2, notes2), ("no_answer", 2, 1, False, ""))

    def test_at_and_above_threshold_escalates_locks_and_appends_exact_note(self):
        status_blank, count_blank, locked_blank, esc_blank, notes_blank = apply_unanswered_call_escalation(
            no_answer_count=2,
            phone_locked=0,
            clean_notes="",
        )
        self.assertEqual(
            (status_blank, count_blank, locked_blank, esc_blank, notes_blank),
            ("in_person", 3, 1, True, UNANSWERED_ESCALATION_NOTE),
        )
        self.assertEqual(
            UNANSWERED_ESCALATION_NOTE,
            "[Auto-escalated to In-Person Visit after 3 unanswered calls]",
        )

        status_existing, count_existing, locked_existing, esc_existing, notes_existing = apply_unanswered_call_escalation(
            no_answer_count=3,
            phone_locked=1,
            clean_notes="Still no answer",
        )
        self.assertEqual(
            (status_existing, count_existing, locked_existing, esc_existing, notes_existing),
            ("in_person", 4, 1, True, f"Still no answer {UNANSWERED_ESCALATION_NOTE}"),
        )


if __name__ == "__main__":
    unittest.main()
