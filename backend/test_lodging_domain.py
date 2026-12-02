import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.lodging import get_lodging_units, get_staff_reservations
from backend.seed import seed_database
from backend.service import MavunqoService


class TestLodgingDomainInventoryRead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_lodging_domain.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

        with cls.service.get_connection() as c:
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, category_id, primary_location_id, slug, trading_name, legal_name,
                       description_en, description_es, status, requests_enabled, has_physical_location, serves_entire_area
                   ) VALUES (
                       'biz_lodg_test', 'user_admin', 'cat_tourism', 'loc_sosua', 'lodging-test-inn',
                       'Lodging Test Inn', 'Lodging Test SRL', 'Active stay test', 'Prueba de estadia',
                       'approved', 1, 1, 1
                   )"""
            )
            c.execute(
                """INSERT INTO lodging_units (
                       id, business_id, unit_number, unit_type, name_en, name_es,
                       description_en, description_es, capacity, base_price_night, currency, is_available, sort_order
                   ) VALUES
                       ('unit_3', 'biz_lodg_test', '103', 'suite', 'Ocean Suite', 'Suite Oceano',
                        'Top floor suite', 'Suite piso superior', 4, 180.0, 'USD', 1, 3),
                       ('unit_1', 'biz_lodg_test', '101', 'private_room', 'Garden Room', 'Habitacion Jardin',
                        'Ground floor room', 'Habitacion planta baja', 2, 75.0, 'USD', 1, 1),
                       ('unit_unavail', 'biz_lodg_test', '102', 'apartment', 'Maintenance Loft', 'Loft Mantenimiento',
                        'Currently unavailable', 'No disponible', 3, 120.0, 'USD', 0, 2)"""
            )
            c.commit()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_id_and_slug_parity_and_return_keys(self):
        by_id = self.service.get_lodging_units("biz_lodg_test")
        by_slug = self.service.get_lodging_units("lodging-test-inn")
        direct = get_lodging_units(self.service.get_connection, "lodging-test-inn")

        self.assertEqual(by_id, by_slug)
        self.assertEqual(by_id, direct)
        self.assertEqual(set(by_id.keys()), {"business_id", "business_name", "units"})
        self.assertEqual(by_id["business_id"], "biz_lodg_test")
        self.assertEqual(by_id["business_name"], "Lodging Test Inn")

    def test_excludes_unavailable_preserves_sort_order_and_full_unit_fields(self):
        res = self.service.get_lodging_units("lodging-test-inn")
        unit_ids = [u["id"] for u in res["units"]]
        self.assertEqual(unit_ids, ["unit_1", "unit_3"])

        first = res["units"][0]
        expected_fields = {
            "id",
            "business_id",
            "unit_number",
            "unit_type",
            "name_en",
            "name_es",
            "description_en",
            "description_es",
            "capacity",
            "base_price_night",
            "currency",
            "is_available",
            "sort_order",
            "created_at",
        }
        self.assertTrue(expected_fields.issubset(first.keys()))
        self.assertEqual(first["unit_number"], "101")
        self.assertEqual(first["unit_type"], "private_room")
        self.assertEqual(first["base_price_night"], 75.0)
        self.assertEqual(first["sort_order"], 1)

    def test_unknown_business_rejected_with_exact_message(self):
        with self.assertRaises(ValueError) as ctx:
            self.service.get_lodging_units("does-not-exist-lodging")
        self.assertEqual(str(ctx.exception), "Business not found.")

    def test_explicit_connection_close_on_success_and_error(self):
        closed_flags = []

        def tracked_factory():
            real_conn = self.service.get_connection()

            class TrackedConn:
                def __init__(self, inner):
                    self._inner = inner

                def execute(self, *args, **kwargs):
                    return self._inner.execute(*args, **kwargs)

                def close(self):
                    closed_flags.append(True)
                    return self._inner.close()

            return TrackedConn(real_conn)

        res = get_lodging_units(tracked_factory, "lodging-test-inn")
        self.assertEqual(len(res["units"]), 2)
        self.assertEqual(len(closed_flags), 1)

        with self.assertRaises(ValueError):
            get_lodging_units(tracked_factory, "missing-lodging-slug")
        self.assertEqual(len(closed_flags), 2)


class TestLodgingDomainStaffReservations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.test_db = os.path.join(cls._tmpdir.name, "test_lodging_staff_res.db")
        conn = init_db(cls.test_db)
        conn.close()
        seed_database(cls.test_db)
        cls.service = MavunqoService(cls.test_db)

        with cls.service.get_connection() as c:
            c.execute(
                """INSERT INTO users (id, full_name, email, password_hash, role)
                   VALUES ('lodg_owner_1', 'Lodg Owner 1', 'lo1@example.com', 'hash', 'owner'),
                          ('lodg_owner_2', 'Lodg Owner 2', 'lo2@example.com', 'hash', 'owner')"""
            )
            c.execute(
                """INSERT INTO businesses (
                       id, owner_id, category_id, primary_location_id, slug, trading_name, legal_name,
                       description_en, description_es, status, requests_enabled, has_physical_location, serves_entire_area
                   ) VALUES
                       ('biz_sr_1', 'lodg_owner_1', 'cat_tourism', 'loc_sosua', 'sr-inn-1',
                        'SR Inn 1', 'SR Inn 1 SRL', 'Desc', 'Desc', 'approved', 1, 1, 1),
                       ('biz_sr_2', 'lodg_owner_2', 'cat_tourism', 'loc_sosua', 'sr-inn-2',
                        'SR Inn 2', 'SR Inn 2 SRL', 'Desc', 'Desc', 'approved', 1, 1, 1),
                       ('biz_sr_empty', 'lodg_owner_1', 'cat_tourism', 'loc_sosua', 'sr-inn-empty',
                        'SR Empty', 'SR Empty SRL', 'Desc', 'Desc', 'approved', 1, 1, 1)"""
            )
            c.execute(
                """INSERT INTO lodging_units (
                       id, business_id, unit_number, unit_type, name_en, name_es,
                       capacity, base_price_night, currency, is_available, sort_order
                   ) VALUES
                       ('u_sr_1', 'biz_sr_1', '201', 'suite', 'Coral Suite', 'Suite Coral', 2, 150.0, 'USD', 1, 1),
                       ('u_sr_2', 'biz_sr_2', '301', 'private_room', 'Palm Room', 'Habitacion Palma', 2, 90.0, 'USD', 1, 1)"""
            )
            c.execute(
                """INSERT INTO reservations (
                       id, reservation_code, business_id, unit_id, guest_name, guest_contact,
                       check_in_date, check_out_date, nights, guest_count, nightly_rate, total_amount,
                       status, status_token, created_at
                   ) VALUES
                       ('res_late', 'RES-103', 'biz_sr_1', 'u_sr_1', 'Guest Late', '+18090000003',
                        '2026-12-10', '2026-12-12', 2, 2, 150.0, 300.0,
                        'confirmed', 'tok_res_late', '2026-12-01 09:00:00'),
                       ('res_early_older', 'RES-101', 'biz_sr_1', 'u_sr_1', 'Guest Early Older', '+18090000001',
                        '2026-12-05', '2026-12-06', 1, 1, 150.0, 150.0,
                        'confirmed', 'tok_res_eo', '2026-12-01 08:00:00'),
                       ('res_early_newer', 'RES-102', 'biz_sr_1', 'u_sr_1', 'Guest Early Newer', '+18090000002',
                        '2026-12-05', '2026-12-07', 2, 2, 150.0, 300.0,
                        'checked_in', 'tok_res_en', '2026-12-02 10:00:00'),
                       ('res_other_biz', 'RES-201', 'biz_sr_2', 'u_sr_2', 'Other Biz Guest', '+18090000004',
                        '2026-12-04', '2026-12-05', 1, 1, 90.0, 90.0,
                        'confirmed', 'tok_res_other', '2026-12-02 11:00:00')"""
            )
            c.commit()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def test_denied_access_for_non_owner(self):
        with self.assertRaises(PermissionError) as ctx:
            self.service.get_staff_reservations("lodg_owner_2", "biz_sr_1")
        self.assertEqual(str(ctx.exception), "Access denied.")

    def test_tenant_isolation_ordering_joined_fields_and_empty_response(self):
        rows = self.service.get_staff_reservations("lodg_owner_1", "biz_sr_1")
        direct = get_staff_reservations(self.service.get_connection, "biz_sr_1")
        self.assertEqual(rows, direct)
        self.assertEqual([r["id"] for r in rows], ["res_early_newer", "res_early_older", "res_late"])

        first = rows[0]
        self.assertEqual(first["unit_number"], "201")
        self.assertEqual(first["unit_name_en"], "Coral Suite")
        self.assertEqual(first["unit_type"], "suite")
        self.assertEqual(first["reservation_code"], "RES-102")
        self.assertEqual(first["guest_name"], "Guest Early Newer")
        self.assertEqual(first["status"], "checked_in")

        empty_rows = self.service.get_staff_reservations("lodg_owner_1", "biz_sr_empty")
        self.assertEqual(empty_rows, [])


if __name__ == "__main__":
    unittest.main()
