import json
import unittest

from backend.domains.business_hours import format_business_hours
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


if __name__ == "__main__":
    unittest.main()
