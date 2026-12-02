import unittest

from backend.domains.onboarding import (
    CATEGORY_KEYWORD_GROUPS,
    classify_onboarding_category,
)
from backend.whatsapp_onboarding import _category_key


class TestOnboardingCategoryClassification(unittest.TestCase):
    def test_each_category_group_keywords_and_facade_parity(self):
        expected_groups = (
            ("food", ("food", "restaurant", "restaurante", "comida", "cafe", "bar", "colmado")),
            ("wellness", ("massage", "masaje", "spa", "beauty", "belleza", "salon", "therapy", "terapia", "health", "salud")),
            ("lodging", ("hotel", "villa", "hostel", "lodging", "alojamiento", "rental", "hospedaje")),
            ("tours", ("tour", "excursion", "waterfall", "charcos", "catamaran", "activity", "actividad")),
            ("auto", ("auto", "car", "vehicle", "vehiculo", "mechanic", "mecanico", "dealer", "rent a car")),
            ("professional", ("legal", "law", "abogado", "account", "contable", "insurance", "seguro", "consult")),
            ("retail", ("retail", "tienda", "fashion", "ropa", "grocery", "market", "shop")),
        )
        self.assertEqual(CATEGORY_KEYWORD_GROUPS, expected_groups)
        for key, terms in expected_groups:
            for term in terms:
                self.assertEqual(classify_onboarding_category(term), key)
                self.assertEqual(_category_key(term), key)

    def test_mixed_case_and_substring_matching(self):
        self.assertEqual(_category_key("Restaurante El Batey"), "food")
        self.assertEqual(_category_key("SosuA MASAJE & SPA"), "wellness")
        self.assertEqual(_category_key("Boutique VILLA Rental"), "lodging")
        self.assertEqual(_category_key("27 CHARCOS Waterfall"), "tours")
        self.assertEqual(_category_key("Caribe RENT A CAR Dealer"), "auto")
        self.assertEqual(_category_key("Bufete de ABOGADOS y Consultores"), "professional")
        self.assertEqual(_category_key("SuperMARKET y Tienda"), "retail")

    def test_first_match_precedence_on_overlaps(self):
        # food before lodging/tours/retail
        self.assertEqual(_category_key("Hotel Restaurant & Bar"), "food")
        self.assertEqual(_category_key("Colmado Market Shop"), "food")
        # wellness before lodging/tours
        self.assertEqual(_category_key("Spa Hotel & Excursion"), "wellness")
        # lodging before auto ("rental" vs "rent a car" / "car")
        self.assertEqual(_category_key("Car Rental & Lodging"), "lodging")
        # tours before auto ("catamaran" contains "car"? no, explicit overlap)
        self.assertEqual(_category_key("Catamaran Tour & Auto"), "tours")
        # auto before professional/retail
        self.assertEqual(_category_key("Auto Insurance Shop"), "auto")
        # professional before retail
        self.assertEqual(_category_key("Legal Consultation Shop"), "professional")

    def test_empty_none_and_unknown_fallback_to_general(self):
        for raw in (None, "", "   ", "photography studio", "real estate", "12345"):
            self.assertEqual(classify_onboarding_category(raw), "general")
            self.assertEqual(_category_key(raw), "general")


if __name__ == "__main__":
    unittest.main()
