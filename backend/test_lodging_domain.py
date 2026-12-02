import os
import tempfile
import unittest

from backend.db import init_db
from backend.domains.lodging import get_lodging_units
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


if __name__ == "__main__":
    unittest.main()
