import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.directory import (
    fetch_search_results,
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

    def test_search_result_assembly_shape_service_limit_areas_empty_and_approval(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_owner', 'owner@example.com', 'hash', 'Owner User', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_food', 'food', 'Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_sosua', 'Sosua', 'Puerto Plata Province', 'active', 1, 1),
                          ('loc_cabarete', 'Cabarete', 'Puerto Plata Province', 'active', 1, 2)"""
            )
            c.execute(
                """INSERT INTO businesses (id, owner_id, trading_name, slug, category_id, primary_location_id, description_en, description_es, status)
                   VALUES ('biz_approved', 'usr_owner', 'Approved Bistro', 'approved-bistro', 'cat_food', 'loc_sosua', 'Approved desc', 'Desc aprobada', 'approved'),
                          ('biz_pending', 'usr_owner', 'Pending Bistro', 'pending-bistro', 'cat_food', 'loc_sosua', 'Pending desc', 'Desc pendiente', 'pending')"""
            )
            c.execute(
                """INSERT INTO services (id, business_id, name_en, name_es, price, currency, display_price, sort_order)
                   VALUES ('svc_5', 'biz_approved', 'Fifth', 'Quinto', 500, 'DOP', 'RD$500', 50),
                          ('svc_2', 'biz_approved', 'Second', 'Segundo', 200, 'DOP', 'RD$200', 20),
                          ('svc_4', 'biz_approved', 'Fourth', 'Cuarto', 400, 'DOP', 'RD$400', 40),
                          ('svc_1', 'biz_approved', 'First', 'Primero', 100, 'DOP', 'RD$100', 10),
                          ('svc_3', 'biz_approved', 'Third', 'Tercero', 300, 'DOP', 'RD$300', 30)"""
            )
            c.execute(
                """INSERT INTO business_service_areas (business_id, location_id)
                   VALUES ('biz_approved', 'loc_sosua'),
                          ('biz_approved', 'loc_cabarete')"""
            )
            c.commit()

        results = self.service.search_businesses()
        self.assertEqual([r["id"] for r in results], ["biz_approved"])
        row = results[0]
        self.assertEqual(row["trading_name"], "Approved Bistro")
        self.assertEqual(row["category_slug"], "food")
        self.assertEqual(row["location_name"], "Sosua")
        self.assertEqual(
            [s["name_en"] for s in row["services_summary"]],
            ["First", "Second", "Third", "Fourth"],
        )
        self.assertEqual(
            set(row["services_summary"][0].keys()),
            {"name_en", "name_es", "price", "currency", "display_price"},
        )
        self.assertEqual(set(row["service_areas"]), {"Sosua", "Cabarete"})

        # Direct helper empty results
        empty = fetch_search_results(
            self.service.get_connection,
            "SELECT b.id FROM businesses b WHERE b.status = 'approved' AND b.id = ?",
            ["does_not_exist"],
        )
        self.assertEqual(empty, [])
        self.assertEqual(self.service.search_businesses(q="nomatchxyz"), [])


if __name__ == "__main__":
    unittest.main()
