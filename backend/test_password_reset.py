import json
import os
import tempfile
import unittest

import backend.server as _server
from backend.auth import generate_token
from backend.db import init_db
from backend.seed import seed_database
from backend.test_http import invoke_handler


class TestPasswordResetFlows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_reset.db")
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

    def test_forgot_password_non_enumerating_and_channels(self):
        for payload in [
            {"email": "nonexistent@mavunqo.com", "channel": "email"},
            {"email": "staff1@mavunqo.com", "channel": "email"},
            {"email": "staff2@mavunqo.com", "channel": "whatsapp"},
        ]:
            st, body = invoke_handler("POST", "/api/auth/forgot-password", body=payload)
            self.assertEqual(st, 200)
            data = json.loads(body.decode("utf-8"))
            self.assertTrue(data["success"])
            self.assertNotIn("reset_token", data)

    def test_admin_reset_override_rbac_and_single_use_reset(self):
        staff_token = generate_token("user_staff_1", "staff1@mavunqo.com", "staff")
        st_forbidden, _ = invoke_handler(
            "POST",
            "/api/admin/users/reset-link",
            headers={"Authorization": f"Bearer {staff_token}"},
            body={"email": "staff2@mavunqo.com"},
        )
        self.assertEqual(st_forbidden, 403)

        admin_token = generate_token("user_admin", "admin@mavunqo.com", "admin")
        st_ok, body_ok = invoke_handler(
            "POST",
            "/api/admin/users/reset-link",
            headers={"Authorization": f"Bearer {admin_token}"},
            body={"email": "staff1@mavunqo.com", "channel": "whatsapp"},
        )
        self.assertEqual(st_ok, 200)
        res_data = json.loads(body_ok.decode("utf-8"))
        reset_token = res_data["reset_token"]
        self.assertTrue(res_data["reset_url"].startswith("/login?reset_token="))

        # Short password rejected
        st_short, _ = invoke_handler(
            "POST",
            "/api/auth/reset-password",
            body={"token": reset_token, "new_password": "short"},
        )
        self.assertEqual(st_short, 400)

        # Valid password succeeds
        st_reset, _ = invoke_handler(
            "POST",
            "/api/auth/reset-password",
            body={"token": reset_token, "new_password": "NewStaffPass2026!"},
        )
        self.assertEqual(st_reset, 200)

        # Replay of used token rejected
        st_replay, _ = invoke_handler(
            "POST",
            "/api/auth/reset-password",
            body={"token": reset_token, "new_password": "AnotherPass2026!"},
        )
        self.assertEqual(st_replay, 400)

        # Login with new password succeeds
        st_login, _ = invoke_handler(
            "POST",
            "/api/auth/login",
            body={"email": "staff1@mavunqo.com", "password": "NewStaffPass2026!"},
        )
        self.assertEqual(st_login, 200)


if __name__ == "__main__":
    unittest.main()
