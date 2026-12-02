import json
import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.business_hours import format_business_hours, parse_storefront_hours
from backend.service import MavunqoService


class TestBusinessHoursFormatting(unittest.TestCase):
    def test_valid_hours_languages_day_ordering_and_closed_translation(self):
        raw = json.dumps(
            {
                "monday_friday": "9:00 AM - 6:00 PM",
                "saturday": "10:00 AM - 4:00 PM",
                "sunday": " closed ",
            }
        )
        en = MavunqoService._format_hours_dict(raw, "en")
        es = MavunqoService._format_hours_dict(raw, "es")
        fr = MavunqoService._format_hours_dict(raw, "fr")

        self.assertEqual(
            en,
            "Monday – Friday: 9:00 AM - 6:00 PM; Saturday: 10:00 AM - 4:00 PM; Sunday: Closed",
        )
        self.assertEqual(
            es,
            "Lunes – Viernes: 9:00 AM - 6:00 PM; Sábado: 10:00 AM - 4:00 PM; Domingo: Cerrado",
        )
        self.assertEqual(
            fr,
            "Lundi – Vendredi: 9:00 AM - 6:00 PM; Samedi: 10:00 AM - 4:00 PM; Dimanche: Fermé",
        )
        self.assertEqual(format_business_hours(raw, "es"), es)

    def test_custom_keys_capitalization_and_unknown_language_fallback_to_en(self):
        raw = json.dumps(
            {
                "monday_saturday": "8:00 AM - 5:00 PM",
                "daily": "24/7",
                "rooftop_lounge": "4:00 PM - 1:00 AM",
                "holiday_hours": "CLOSED",
            }
        )
        de_fallback = MavunqoService._format_hours_dict(raw, "de")
        self.assertEqual(
            de_fallback,
            "Monday – Saturday: 8:00 AM - 5:00 PM; Daily: 24/7; Rooftop – Lounge: 4:00 PM - 1:00 AM; Holiday – Hours: Closed",
        )

    def test_empty_and_malformed_inputs_return_empty_string(self):
        for raw in (None, "", "{}", "   ", "{bad-json", "[]", "123", '"string"'):
            self.assertEqual(format_business_hours(raw, "en"), "")
            self.assertEqual(MavunqoService._format_hours_dict(raw, "es"), "")


class TestStorefrontHoursParsing(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.test_db = os.path.join(self._tmpdir.name, "test_storefront_hours.db")
        conn = init_db(self.test_db)
        conn.close()
        self.service = MavunqoService(self.test_db)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_parse_storefront_hours_valid_non_object_missing_and_malformed(self):
        self.assertEqual(
            parse_storefront_hours('{"monday_friday": "9-5"}'),
            {"monday_friday": "9-5"},
        )
        self.assertEqual(parse_storefront_hours('["Mon", "Tue"]'), ["Mon", "Tue"])
        self.assertEqual(parse_storefront_hours("123"), 123)
        self.assertEqual(parse_storefront_hours('"24/7"'), "24/7")
        self.assertIsNone(parse_storefront_hours("null"))
        self.assertEqual(parse_storefront_hours(None), {})
        self.assertEqual(parse_storefront_hours(""), {})
        self.assertEqual(parse_storefront_hours("   "), {})
        self.assertEqual(parse_storefront_hours("{bad-json"), {})

    def test_get_business_by_slug_preserves_hours_and_raw_hours_json(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_hrs', 'hrs@example.com', 'hash', 'Hours Owner', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_hrs', 'food', 'Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_hrs', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (id, owner_id, trading_name, slug, category_id, primary_location_id, description_en, description_es, hours_json, status)
                   VALUES ('biz_obj', 'usr_hrs', 'Obj Biz', 'obj-biz', 'cat_hrs', 'loc_hrs', 'En', 'Es', '{"daily":"9-6"}', 'approved'),
                          ('biz_arr', 'usr_hrs', 'Arr Biz', 'arr-biz', 'cat_hrs', 'loc_hrs', 'En', 'Es', '["9-5"]', 'approved'),
                          ('biz_bad', 'usr_hrs', 'Bad Biz', 'bad-biz', 'cat_hrs', 'loc_hrs', 'En', 'Es', '{bad', 'approved'),
                          ('biz_none', 'usr_hrs', 'None Biz', 'none-biz', 'cat_hrs', 'loc_hrs', 'En', 'Es', NULL, 'approved')"""
            )
            c.commit()

        obj_biz = self.service.get_business_by_slug("obj-biz")
        self.assertEqual(obj_biz["hours"], {"daily": "9-6"})
        self.assertEqual(obj_biz["hours_json"], '{"daily":"9-6"}')

        arr_biz = self.service.get_business_by_slug("arr-biz")
        self.assertEqual(arr_biz["hours"], ["9-5"])
        self.assertEqual(arr_biz["hours_json"], '["9-5"]')

        bad_biz = self.service.get_business_by_slug("bad-biz")
        self.assertEqual(bad_biz["hours"], {})
        self.assertEqual(bad_biz["hours_json"], "{bad")

        none_biz = self.service.get_business_by_slug("none-biz")
        self.assertEqual(none_biz["hours"], {})
        self.assertIsNone(none_biz["hours_json"])


if __name__ == "__main__":
    unittest.main()
