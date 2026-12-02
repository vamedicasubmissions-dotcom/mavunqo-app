import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.directory import (
    get_categories,
    get_locations,
    normalize_search_filters,
    resolve_location_alias,
)
from backend.service import MavunqoService


class TestDirectoryMetadataReads(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.test_db = os.path.join(self._tmpdir.name, "test_directory_domain.db")
        conn = init_db(self.test_db)
        conn.close()
        self.service = MavunqoService(self.test_db)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_empty_lists_when_no_metadata_exists(self):
        self.assertEqual(self.service.get_categories(), [])
        self.assertEqual(get_categories(self.service.get_connection), [])
        self.assertEqual(self.service.get_locations(), [])
        self.assertEqual(get_locations(self.service.get_connection), [])

    def test_categories_sort_order_and_full_row_shape(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_b', 'beta', 'Beta', 'Beta ES', 'star', 20),
                          ('cat_a', 'alpha', 'Alpha', 'Alfa ES', 'utensils', 5)"""
            )
            c.commit()

        rows = self.service.get_categories()
        direct = get_categories(self.service.get_connection)
        self.assertEqual(rows, direct)
        self.assertEqual([r["id"] for r in rows], ["cat_a", "cat_b"])
        self.assertEqual(
            set(rows[0].keys()),
            {"id", "slug", "name_en", "name_es", "icon", "sort_order", "parent_category_id", "search_aliases"},
        )
        self.assertEqual(rows[0]["slug"], "alpha")
        self.assertEqual(rows[0]["name_en"], "Alpha")
        self.assertEqual(rows[0]["name_es"], "Alfa ES")
        self.assertEqual(rows[0]["icon"], "utensils")
        self.assertEqual(rows[0]["sort_order"], 5)

    def test_locations_sort_order_and_full_row_shape(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_2', 'Cabarete', 'Puerto Plata Province', 'upcoming', 0, 10),
                          ('loc_1', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.commit()

        rows = self.service.get_locations()
        direct = get_locations(self.service.get_connection)
        self.assertEqual(rows, direct)
        self.assertEqual([r["id"] for r in rows], ["loc_1", "loc_2"])
        self.assertEqual(
            set(rows[0].keys()),
            {"id", "name", "region", "status", "is_launch_market", "sort_order", "search_aliases"},
        )
        self.assertEqual(rows[0]["name"], "Sosua")
        self.assertEqual(rows[0]["status"], "active")
        self.assertEqual(rows[0]["is_launch_market"], 1)
        self.assertEqual(rows[0]["sort_order"], 1)

    def test_search_input_normalization_blank_none_and_mixed_case(self):
        self.assertEqual(normalize_search_filters(), ("", "", ""))
        self.assertEqual(normalize_search_filters(None, None, None), ("", "", ""))
        self.assertEqual(normalize_search_filters("   ", "\t\n", "  "), ("", "", ""))
        self.assertEqual(
            normalize_search_filters("  MaSaJe Sosúa  ", "  Cat_Wellness ", " loc_Sosua\t"),
            ("masaje sosúa", "Cat_Wellness", "loc_Sosua"),
        )

    def test_location_alias_resolution_mixed_case_overlaps_and_unmapped(self):
        self.assertEqual(resolve_location_alias("Montellano"), "loc_montellano")
        self.assertEqual(resolve_location_alias("  SOSUA Beach "), "loc_sosua")
        self.assertEqual(resolve_location_alias("CaBaReTe"), "loc_cabarete")
        self.assertEqual(resolve_location_alias("Puerto"), "loc_puerto_plata")
        self.assertEqual(resolve_location_alias("La Plata"), "loc_puerto_plata")
        self.assertEqual(resolve_location_alias("Puerto Plata"), "loc_puerto_plata")

        # Precedence on overlapping substrings: montellano > sosua > cabarete > puerto/plata
        self.assertEqual(resolve_location_alias("Montellano Sosua"), "loc_montellano")
        self.assertEqual(resolve_location_alias("Sosua Cabarete"), "loc_sosua")
        self.assertEqual(resolve_location_alias("Cabarete Puerto Plata"), "loc_cabarete")

        # Unmapped IDs and fallback strings remain unchanged
        self.assertEqual(resolve_location_alias("loc_custom_123"), "loc_custom_123")
        self.assertEqual(resolve_location_alias("Santiago"), "Santiago")
        self.assertEqual(resolve_location_alias(""), "")


if __name__ == "__main__":
    unittest.main()
