import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.directory import (
    build_search_query,
    fetch_search_results,
    fetch_storefront_business_row,
    fetch_storefront_children,
    get_business_by_slug as domain_get_business_by_slug,
    get_categories,
    get_locations,
    normalize_search_filters,
    record_search_event,
    resolve_location_alias,
    search_businesses as domain_search_businesses,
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

    def test_search_query_construction_filters_bindings_order_and_visibility(self):
        sql_all, params_all = build_search_query()
        self.assertIn("WHERE b.status = 'approved'", sql_all)
        self.assertTrue(sql_all.endswith("ORDER BY b.trading_name ASC"))
        self.assertEqual(params_all, [])

        sql_cat, params_cat = build_search_query(category_id="food")
        self.assertIn("AND (b.category_id = ? OR c.slug = ?)", sql_cat)
        self.assertEqual(params_cat, ["food", "food"])

        sql_loc, params_loc = build_search_query(location_id="Sosua")
        self.assertIn("b.primary_location_id = ?", sql_loc)
        self.assertEqual(params_loc, ["loc_sosua", "%Sosua%", "%sosua%"])

        sql_q, params_q = build_search_query(q="bistro")
        self.assertEqual(params_q, ["%bistro%"] * 12)

        sql_combo, params_combo = build_search_query(q="bistro", category_id="food", location_id="Sosua")
        self.assertEqual(
            params_combo,
            ["food", "food", "loc_sosua", "%Sosua%", "%sosua%"] + ["%bistro%"] * 12,
        )
        self.assertIn("ORDER BY b.trading_name ASC", sql_combo)

        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_owner2', 'owner2@example.com', 'hash', 'Owner Two', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_food', 'food', 'Food', 'Comida', 'utensils', 1),
                          ('cat_spa', 'spa', 'Spa', 'Spa', 'sparkles', 2)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_sosua', 'Sosua', 'Puerto Plata Province', 'active', 1, 1),
                          ('loc_cabarete', 'Cabarete', 'Puerto Plata Province', 'active', 1, 2)"""
            )
            c.execute(
                """INSERT INTO businesses (id, owner_id, trading_name, slug, category_id, primary_location_id, description_en, description_es, status)
                   VALUES ('biz_z', 'usr_owner2', 'Zeta Bistro', 'zeta-bistro', 'cat_food', 'loc_sosua', 'Ocean bistro', 'Bistro mar', 'approved'),
                          ('biz_a', 'usr_owner2', 'Alpha Bistro', 'alpha-bistro', 'cat_food', 'loc_sosua', 'Garden bistro', 'Bistro jardin', 'approved'),
                          ('biz_pending', 'usr_owner2', 'Beta Bistro', 'beta-bistro', 'cat_food', 'loc_sosua', 'Hidden bistro', 'Oculto', 'pending'),
                          ('biz_other', 'usr_owner2', 'Cabarete Spa', 'cabarete-spa', 'cat_spa', 'loc_cabarete', 'Relax spa', 'Spa relax', 'approved')"""
            )
            c.commit()

        self.assertEqual(
            [r["id"] for r in self.service.search_businesses(q="bistro", category_id="food", location_id="Sosua")],
            ["biz_a", "biz_z"],
        )
        self.assertEqual(
            [r["id"] for r in self.service.search_businesses(category_id="spa")],
            ["biz_other"],
        )

    def test_search_event_persistence_known_unknown_blank_and_counts(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_owner3', 'owner3@example.com', 'hash', 'Owner Three', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_food', 'food', 'Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_sosua', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (id, owner_id, trading_name, slug, category_id, primary_location_id, description_en, description_es, status)
                   VALUES ('biz_bistro', 'usr_owner3', 'Ocean Bistro', 'ocean-bistro', 'cat_food', 'loc_sosua', 'Fresh food', 'Comida fresca', 'approved')"""
            )
            c.commit()

        # Known metadata by slug/name with non-blank query and nonzero count
        results = self.service.search_businesses(q="  Ocean ", category_id="food", location_id="Sosua")
        self.assertEqual([r["id"] for r in results], ["biz_bistro"])

        # Unknown metadata, blank query, zero results via direct helper
        unknown_event_id = record_search_event(
            self.service.get_connection,
            "",
            "cat_missing",
            "loc_missing",
            0,
        )

        with self.service.get_connection() as c:
            rows = c.execute(
                "SELECT id, query_text, category_id, location_id, results_count FROM search_events ORDER BY rowid ASC"
            ).fetchall()

        self.assertEqual(len(rows), 2)
        first = dict(rows[0])
        self.assertTrue(first["id"])
        self.assertEqual(first["query_text"], "ocean")
        self.assertEqual(first["category_id"], "cat_food")
        self.assertEqual(first["location_id"], "loc_sosua")
        self.assertEqual(first["results_count"], 1)

        second = dict(rows[1])
        self.assertEqual(second["id"], unknown_event_id)
        self.assertIsNone(second["query_text"])
        self.assertIsNone(second["category_id"])
        self.assertIsNone(second["location_id"])
        self.assertEqual(second["results_count"], 0)

    def test_storefront_children_isolation_shape_order_and_empty(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_sf', 'sf@example.com', 'hash', 'Storefront Owner', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_sf', 'food', 'Food', 'Comida', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_sosua', 'Sosua', 'Puerto Plata Province', 'active', 1, 1),
                          ('loc_cabarete', 'Cabarete', 'Puerto Plata Province', 'active', 1, 2)"""
            )
            c.execute(
                """INSERT INTO businesses (id, owner_id, trading_name, slug, category_id, primary_location_id, description_en, description_es, status)
                   VALUES ('biz_sf_1', 'usr_sf', 'First Biz', 'first-biz', 'cat_sf', 'loc_sosua', 'Desc 1', 'Desc 1', 'approved'),
                          ('biz_sf_2', 'usr_sf', 'Empty Biz', 'empty-biz', 'cat_sf', 'loc_sosua', 'Desc 2', 'Desc 2', 'approved')"""
            )
            c.execute(
                """INSERT INTO services (id, business_id, name_en, name_es, price, currency, display_price, sort_order)
                   VALUES ('svc_sf_b', 'biz_sf_1', 'Second Svc', 'Segundo', 200, 'DOP', 'RD$200', 20),
                          ('svc_sf_a', 'biz_sf_1', 'First Svc', 'Primero', 100, 'DOP', 'RD$100', 10),
                          ('svc_other', 'biz_sf_2', 'Other Svc', 'Otro', 300, 'DOP', 'RD$300', 1)"""
            )
            c.execute(
                """INSERT INTO business_service_areas (business_id, location_id)
                   VALUES ('biz_sf_1', 'loc_sosua'),
                          ('biz_sf_1', 'loc_cabarete')"""
            )
            c.commit()

        # Verify via storefront facade
        biz1 = self.service.get_business_by_slug("first-biz")
        self.assertEqual([s["id"] for s in biz1["services"]], ["svc_sf_a", "svc_sf_b"])
        self.assertIn("description_en", biz1["services"][0])
        self.assertEqual(biz1["services"][0]["sort_order"], 10)
        self.assertEqual(
            {tuple(sorted(a.items())) for a in biz1["service_areas"]},
            {
                tuple(sorted({"id": "loc_sosua", "name": "Sosua"}.items())),
                tuple(sorted({"id": "loc_cabarete", "name": "Cabarete"}.items())),
            },
        )

        # Verify direct helper using caller's connection, plus empty lists for unknown business
        with self.service.get_connection() as c:
            svcs, areas = fetch_storefront_children(c, "biz_sf_1")
            self.assertEqual(svcs, biz1["services"])
            self.assertEqual(areas, biz1["service_areas"])

            empty_svcs, empty_areas = fetch_storefront_children(c, "biz_does_not_exist")
            self.assertEqual(empty_svcs, [])
            self.assertEqual(empty_areas, [])

    def test_storefront_business_row_lookup_approved_pending_missing_and_redaction(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_row', 'row@example.com', 'hash', 'Row Owner', 'owner'),
                          ('usr_admin', 'admin_row@example.com', 'hash', 'Admin Row', 'admin')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_row', 'wellness', 'Wellness', 'Bienestar', 'spa', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_row', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, trading_name, legal_name, slug, category_id,
                       primary_location_id, description_en, description_es, status,
                       rnc_tax_id, rejection_reason, approved_by
                   )
                   VALUES (
                       'biz_row_app', 'usr_row', 'Approved Spa', 'Approved Spa SRL', 'approved-spa',
                       'cat_row', 'loc_row', 'Desc EN', 'Desc ES', 'approved',
                       '123456789', NULL, 'usr_admin'
                   ),
                   (
                       'biz_row_pend', 'usr_row', 'Pending Spa', 'Pending Spa SRL', 'pending-spa',
                       'cat_row', 'loc_row', 'Desc EN', 'Desc ES', 'pending',
                       '987654321', 'Needs docs', NULL
                   )"""
            )
            c.commit()

        with self.service.get_connection() as c:
            app_row = fetch_storefront_business_row(c, "approved-spa")
            self.assertIsNotNone(app_row)
            self.assertEqual(app_row["id"], "biz_row_app")
            self.assertEqual(app_row["category_slug"], "wellness")
            self.assertEqual(app_row["location_name"], "Sosua")
            self.assertEqual(app_row["legal_name"], "Approved Spa SRL")

            self.assertIsNone(fetch_storefront_business_row(c, "pending-spa"))
            pend_row = fetch_storefront_business_row(c, "pending-spa", require_approved=False)
            self.assertIsNotNone(pend_row)
            self.assertEqual(pend_row["id"], "biz_row_pend")
            self.assertEqual(pend_row["rejection_reason"], "Needs docs")

            self.assertIsNone(fetch_storefront_business_row(c, "missing-slug"))

        # Facade redaction regression and internal override parity
        public_app = self.service.get_business_by_slug("approved-spa")
        self.assertIsNotNone(public_app)
        for private_key in ("legal_name", "rnc_tax_id", "rejection_reason", "approved_by"):
            self.assertNotIn(private_key, public_app)

        self.assertIsNone(self.service.get_business_by_slug("pending-spa"))
        internal_pend = self.service.get_business_by_slug("pending-spa", require_approved=False)
        self.assertIsNotNone(internal_pend)
        self.assertEqual(internal_pend["legal_name"], "Pending Spa SRL")
        self.assertEqual(internal_pend["rnc_tax_id"], "987654321")
        self.assertEqual(internal_pend["rejection_reason"], "Needs docs")
        self.assertIsNone(self.service.get_business_by_slug("missing-slug"))

    def test_storefront_orchestration_facade_parity(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_orch', 'orch@example.com', 'hash', 'Orch Owner', 'owner'),
                          ('usr_orch_adm', 'orch_adm@example.com', 'hash', 'Orch Admin', 'admin')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_orch', 'dining', 'Dining', 'Restaurantes', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_orch', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, trading_name, legal_name, slug, category_id,
                       primary_location_id, description_en, description_es, hours_json,
                       status, rnc_tax_id, rejection_reason, approved_by
                   )
                   VALUES (
                       'biz_orch_app', 'usr_orch', 'Orch Bistro', 'Orch Bistro SRL', 'orch-bistro',
                       'cat_orch', 'loc_orch', 'Desc EN', 'Desc ES', '{"daily":"8-10"}',
                       'approved', '111222333', NULL, 'usr_orch_adm'
                   ),
                   (
                       'biz_orch_pend', 'usr_orch', 'Orch Pending', 'Orch Pending SRL', 'orch-pending',
                       'cat_orch', 'loc_orch', 'Desc EN', 'Desc ES', '["9-5"]',
                       'pending', '444555666', 'Awaiting review', NULL
                   )"""
            )
            c.execute(
                """INSERT INTO services (id, business_id, name_en, name_es, price, currency, display_price, sort_order)
                   VALUES ('svc_orch_1', 'biz_orch_app', 'Breakfast', 'Desayuno', 350, 'DOP', 'RD$350', 1)"""
            )
            c.execute(
                """INSERT INTO business_service_areas (business_id, location_id)
                   VALUES ('biz_orch_app', 'loc_orch')"""
            )
            c.commit()

        facade_app = self.service.get_business_by_slug("orch-bistro")
        direct_app = domain_get_business_by_slug(self.service.get_connection, "orch-bistro")
        self.assertEqual(facade_app, direct_app)
        self.assertEqual(facade_app["hours"], {"daily": "8-10"})
        self.assertEqual([s["id"] for s in facade_app["services"]], ["svc_orch_1"])
        self.assertEqual(facade_app["service_areas"], [{"id": "loc_orch", "name": "Sosua"}])
        for private_key in ("legal_name", "rnc_tax_id", "rejection_reason", "approved_by"):
            self.assertNotIn(private_key, facade_app)

        self.assertIsNone(self.service.get_business_by_slug("orch-pending"))
        self.assertIsNone(domain_get_business_by_slug(self.service.get_connection, "orch-pending"))

        facade_pend = self.service.get_business_by_slug("orch-pending", require_approved=False)
        direct_pend = domain_get_business_by_slug(
            self.service.get_connection,
            "orch-pending",
            require_approved=False,
        )
        self.assertEqual(facade_pend, direct_pend)
        self.assertEqual(facade_pend["hours"], ["9-5"])
        self.assertEqual(facade_pend["legal_name"], "Orch Pending SRL")
        self.assertEqual(facade_pend["rejection_reason"], "Awaiting review")

        self.assertIsNone(self.service.get_business_by_slug("orch-missing"))
        self.assertIsNone(domain_get_business_by_slug(self.service.get_connection, "orch-missing"))

    def test_search_orchestration_results_and_single_event_per_call(self):
        with self.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, email, password_hash, full_name, role)
                   VALUES ('usr_s_orch', 'sorch@example.com', 'hash', 'Search Orch', 'owner')"""
            )
            c.execute(
                """INSERT INTO categories (id, slug, name_en, name_es, icon, sort_order)
                   VALUES ('cat_s_orch', 'dining', 'Dining', 'Restaurantes', 'utensils', 1)"""
            )
            c.execute(
                """INSERT INTO locations (id, name, region, status, is_launch_market, sort_order)
                   VALUES ('loc_sosua', 'Sosua', 'Puerto Plata Province', 'active', 1, 1)"""
            )
            c.execute(
                """INSERT INTO businesses (id, owner_id, trading_name, slug, category_id, primary_location_id, description_en, description_es, status)
                   VALUES ('biz_s_1', 'usr_s_orch', 'Bay Cafe', 'bay-cafe', 'cat_s_orch', 'loc_sosua', 'Morning cafe', 'Cafe manana', 'approved'),
                          ('biz_s_pend', 'usr_s_orch', 'Bay Hidden', 'bay-hidden', 'cat_s_orch', 'loc_sosua', 'Hidden cafe', 'Cafe oculto', 'pending')"""
            )
            c.commit()

        facade_match = self.service.search_businesses(
            q="  Bay ",
            category_id="dining",
            location_id="Sosua",
            lang="es",
        )
        direct_match = domain_search_businesses(
            self.service.get_connection,
            q="  Bay ",
            category_id="dining",
            location_id="Sosua",
            lang="es",
        )
        self.assertEqual(facade_match, direct_match)
        self.assertEqual([r["id"] for r in facade_match], ["biz_s_1"])

        empty_res = self.service.search_businesses(q="no-such-match", lang="en")
        self.assertEqual(empty_res, [])

        with self.service.get_connection() as c:
            events = [
                dict(r)
                for r in c.execute(
                    "SELECT query_text, category_id, location_id, results_count FROM search_events ORDER BY rowid ASC"
                ).fetchall()
            ]

        self.assertEqual(len(events), 3)
        self.assertEqual(
            events[0],
            {
                "query_text": "bay",
                "category_id": "cat_s_orch",
                "location_id": "loc_sosua",
                "results_count": 1,
            },
        )
        self.assertEqual(events[1], events[0])
        self.assertEqual(
            events[2],
            {
                "query_text": "no-such-match",
                "category_id": None,
                "location_id": None,
                "results_count": 0,
            },
        )


if __name__ == "__main__":
    unittest.main()
