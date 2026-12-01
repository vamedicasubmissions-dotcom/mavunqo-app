import json
import os
import tempfile
import unittest

import backend.server as _server
from backend.auth import generate_token
from backend.db import init_db
from backend.seed import seed_database
from backend.test_http import invoke_handler


class TestOutreachEscalationAndLocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_outreach.db")
        cls._orig_paths = (
            _server.DB_PATH,
            _server.service.db_path,
            _server.wa_service.db_path,
            _server.wa_bot.db_path,
            _server.security_monitor.db_path,
        )
        _server.DB_PATH = cls.test_db
        _server.service.db_path = cls.test_db
        _server.wa_service.db_path = cls.test_db
        _server.wa_bot.db_path = cls.test_db
        _server.security_monitor.db_path = cls.test_db

        init_db(cls.test_db)
        seed_database(cls.test_db)

    @classmethod
    def tearDownClass(cls):
        (
            _server.DB_PATH,
            _server.service.db_path,
            _server.wa_service.db_path,
            _server.wa_bot.db_path,
            _server.security_monitor.db_path,
        ) = cls._orig_paths
        cls._tmpdir.cleanup()

    def test_three_no_answers_escalate_to_in_person_and_lock_phone(self):
        staff_token = generate_token("user_staff_1", "staff1@mavunqo.com", "staff")
        st_create, body_create = invoke_handler(
            "POST",
            "/api/outreach/leads",
            headers={"Authorization": f"Bearer {staff_token}"},
            body={
                "business_name": "Test Colmado North",
                "phone": "+1-809-555-0190",
                "email": "owner@colmadonorth.test",
                "town": "Sosúa",
                "assigned_to": "user_staff_2",
            },
        )
        self.assertEqual(st_create, 201)
        lead_id = json.loads(body_create.decode("utf-8"))["lead_id"]

        # Staff cannot assign a new lead to another representative.
        with _server.service.get_connection() as conn:
            assigned = conn.execute(
                "SELECT assigned_to, email FROM outreach_leads WHERE id = ?", (lead_id,)
            ).fetchone()
        self.assertEqual(assigned["assigned_to"], "user_staff_1")
        self.assertEqual(assigned["email"], "owner@colmadonorth.test")

        for attempt in (1, 2):
            st, body = invoke_handler(
                "POST",
                f"/api/outreach/leads/{lead_id}/log-call",
                headers={"Authorization": f"Bearer {staff_token}"},
                body={"status": "no_answer", "notes": f"Attempt {attempt}"},
            )
            self.assertEqual(st, 200)
            res = json.loads(body.decode("utf-8"))
            self.assertEqual(res["status"], "no_answer")
            self.assertFalse(res["phone_locked"])

        # 3rd no_answer auto-escalates to in_person + locks phone
        st3, body3 = invoke_handler(
            "POST",
            f"/api/outreach/leads/{lead_id}/log-call",
            headers={"Authorization": f"Bearer {staff_token}"},
            body={"status": "no_answer", "next_followup_at": "2026-12-03T10:30"},
        )
        self.assertEqual(st3, 200)
        res3 = json.loads(body3.decode("utf-8"))
        self.assertEqual(res3["status"], "in_person")
        self.assertTrue(res3["phone_locked"])
        self.assertTrue(res3["auto_escalated"])
        self.assertEqual(res3["next_followup_at"], "2026-12-03T10:30")

    def test_not_interested_locks_lead_for_staff_until_admin_reopens(self):
        staff_token = generate_token("user_staff_2", "staff2@mavunqo.com", "staff")
        admin_token = generate_token("user_admin", "admin@mavunqo.com", "admin")
        st_create, body_create = invoke_handler(
            "POST",
            "/api/outreach/leads",
            headers={"Authorization": f"Bearer {staff_token}"},
            body={"business_name": "Decline Test Cafe", "phone": "+1-809-555-0191"},
        )
        self.assertEqual(st_create, 201)
        lead_id = json.loads(body_create.decode("utf-8"))["lead_id"]

        st_ni, _ = invoke_handler(
            "POST",
            f"/api/outreach/leads/{lead_id}/log-call",
            headers={"Authorization": f"Bearer {staff_token}"},
            body={"status": "not_interested", "notes": "Owner declined"},
        )
        self.assertEqual(st_ni, 200)

        # Staff cannot update locked lead
        st_locked, _ = invoke_handler(
            "POST",
            f"/api/outreach/leads/{lead_id}/log-call",
            headers={"Authorization": f"Bearer {staff_token}"},
            body={"status": "interested"},
        )
        self.assertEqual(st_locked, 403)

        # Admin can reopen
        st_reopen, _ = invoke_handler(
            "POST",
            f"/api/outreach/leads/{lead_id}/log-call",
            headers={"Authorization": f"Bearer {admin_token}"},
            body={"status": "new", "notes": "Admin reopened"},
        )
        self.assertEqual(st_reopen, 200)


if __name__ == "__main__":
    unittest.main()
