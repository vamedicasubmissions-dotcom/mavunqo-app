import json
import os
import tempfile
import unittest
from contextlib import contextmanager

from backend.db import get_connection, init_db
from backend.whatsapp_gateway import WhatsAppCloudClient, verify_webhook_signature
from backend.whatsapp_onboarding import WhatsAppOnboardingService


@contextmanager
def closing_connection(db_path):
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


class TestWhatsAppMerchantOnboarding(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "onboarding.db")
        init_db(self.db_path).close()
        self.service = WhatsAppOnboardingService(self.db_path)
        self.phone = "+1 809 555 0199"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_complete_bilingual_category_flow_and_approval(self):
        result = self.service.handle_message(self.phone, "REGISTRAR", language="es")
        self.assertTrue(result["handled"])
        self.assertIn("nombre público", result["response"])

        answers = [
            "Cocina Doña Ana",
            "Restaurante y comida criolla",
            "Sosúa y Cabarete",
            "Lunes a sábado, 8am a 8pm",
            "Pollo RD 500; pescado RD 750",
            "Confirmamos, cocinamos, empacamos y entregamos",
            "Efectivo y transferencia",
            "Confirmamos y actualizamos por WhatsApp",
            "Ana Pérez",
        ]
        for answer in answers:
            result = self.service.handle_message(self.phone, answer)

        self.assertIn("empaque", result["response"])
        result = self.service.handle_message(self.phone, "Usamos empaques ventilados y confirmamos sustituciones")
        self.assertEqual(result["status"], "awaiting_approval")
        self.assertIn("Resumen para aprobar", result["response"])

        result = self.service.handle_message(self.phone, "APROBAR")
        self.assertEqual(result["status"], "submitted")
        with closing_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM merchant_onboarding_sessions").fetchone()
            self.assertEqual(row["status"], "submitted")
            self.assertEqual(row["owner_approved"], 1)
            self.assertEqual(row["category_key"], "food")
            saved = json.loads(row["answers_json"])
            self.assertEqual(saved["business_name"], "Cocina Doña Ana")
            self.assertNotIn("5550199", row["phone_masked"])

    def test_pause_resume_progress_and_rep_escalation(self):
        self.service.handle_message(self.phone, "ONBOARD", language="en")
        paused = self.service.handle_message(self.phone, "PAUSE")
        self.assertEqual(paused["status"], "paused")
        resumed = self.service.handle_message(self.phone, "CONTINUE")
        self.assertEqual(resumed["status"], "active")
        progress = self.service.handle_message(self.phone, "STATUS")
        self.assertIn("0 of 10", progress["response"])

        with closing_connection(self.db_path) as conn:
            row = conn.execute("SELECT id FROM merchant_onboarding_sessions").fetchone()
            session_id = row["id"]
            conn.execute(
                "UPDATE merchant_onboarding_sessions SET next_reminder_at='2000-01-01T00:00:00+00:00' WHERE id=?",
                (session_id,),
            )
            conn.commit()

        due = self.service.list_due_reminders()
        self.assertEqual(len(due), 1)
        self.service.mark_reminder_sent(session_id)
        with closing_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE merchant_onboarding_sessions SET next_reminder_at='2000-01-01T00:00:00+00:00' WHERE id=?",
                (session_id,),
            )
            conn.commit()
        self.service.mark_reminder_sent(session_id)
        with closing_connection(self.db_path) as conn:
            row = conn.execute("SELECT status, reminder_count FROM merchant_onboarding_sessions WHERE id=?", (session_id,)).fetchone()
            self.assertEqual(row["status"], "needs_rep_review")
            self.assertEqual(row["reminder_count"], 2)

    def test_sensitive_phone_in_answer_is_redacted_and_transport_defaults_off(self):
        self.service.handle_message(self.phone, "ONBOARD", language="en")
        self.service.handle_message(self.phone, "Call 809-555-7777 for My Store")
        with closing_connection(self.db_path) as conn:
            row = conn.execute("SELECT answers_json FROM merchant_onboarding_sessions").fetchone()
            self.assertNotIn("809-555-7777", row["answers_json"])
            self.assertIn("[REDACTED_PHONE]", row["answers_json"])

        client = WhatsAppCloudClient(access_token="", phone_number_id="")
        self.assertFalse(client.configured)
        self.assertEqual(client.send_text(self.phone, "hello")["status"], "not_configured")
        self.assertFalse(verify_webhook_signature(b"{}", "sha256=abc", ""))


if __name__ == "__main__":
    unittest.main()
