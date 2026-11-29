"""Test-only data used by isolated backend test databases.

The placeholder businesses in this module must never be imported by production
startup or seed code. They exist only to preserve legacy test coverage.
"""

import json

from backend.auth import hash_password
from backend.db import get_connection


def seed_retired_placeholder_fixtures(db_path: str):
    """Insert the two retired demo businesses into an isolated test database."""
    conn = get_connection(db_path)
    try:
        conn.executemany(
            """INSERT OR IGNORE INTO users (id, email, password_hash, full_name, role)
               VALUES (?, ?, ?, ?, 'owner')""",
            [
                (
                    "user_carlos_villas",
                    "carlos@sosuavillas.test",
                    hash_password("TestOwnerPass2026!"),
                    "Carlos Test Fixture",
                ),
                (
                    "user_rosa_autofix",
                    "rosa@caribefix.test",
                    hash_password("TestOwnerPass2026!"),
                    "Rosa Test Fixture",
                ),
            ],
        )

        businesses = [
            (
                "biz_sosua_villas",
                "user_carlos_villas",
                "Sosúa Ocean View Villa Rentals",
                "Inversiones Martinez Test SRL",
                "sosua-ocean-view-villas",
                "cat_tourism",
                "loc_sosua",
                "Test-only villa rental listing.",
                "Anuncio de prueba de alquiler de villa.",
                "https://example-sosua-villas.com",
                "+18095550192",
                "+18095550192",
                "villa@example.test",
                json.dumps({"monday_friday": "8:00 AM - 6:00 PM"}),
            ),
            (
                "biz_caribe_fix",
                "user_rosa_autofix",
                "Caribe Fix Auto & AC",
                "Caribe Fix Test SRL",
                "caribe-fix-auto",
                "cat_auto",
                "loc_sosua",
                "Test-only automotive service listing.",
                "Anuncio de prueba de servicio automotriz.",
                None,
                "+18095550843",
                "+18095550843",
                "auto@example.test",
                json.dumps({"monday_friday": "7:30 AM - 5:30 PM"}),
            ),
        ]
        conn.executemany(
            """INSERT OR IGNORE INTO businesses (
                   id, owner_id, trading_name, legal_name, slug, category_id,
                   primary_location_id, description_en, description_es, status,
                   requests_enabled, has_physical_location, serves_entire_area,
                   website_url, whatsapp, phone, public_email, hours_json
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'approved', 1, 1, 1,
                         ?, ?, ?, ?, ?)""",
            businesses,
        )

        conn.executemany(
            """INSERT OR IGNORE INTO business_service_areas (business_id, location_id)
               VALUES (?, ?)""",
            [
                ("biz_sosua_villas", "loc_sosua"),
                ("biz_sosua_villas", "loc_cabarete"),
                ("biz_caribe_fix", "loc_sosua"),
            ],
        )

        conn.executemany(
            """INSERT OR IGNORE INTO services (
                   id, business_id, name_en, name_es, description_en,
                   description_es, price, currency, display_price, sort_order
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    "srv_1_1",
                    "biz_sosua_villas",
                    "3-Bedroom Ocean Villa Rental",
                    "Alquiler Villa 3 Habitaciones Vista al Mar",
                    "Test-only priced villa service.",
                    "Servicio de villa con precio solo para pruebas.",
                    250.0,
                    "USD",
                    1,
                    1,
                ),
                (
                    "srv_1_2",
                    "biz_sosua_villas",
                    "Full Property Management",
                    "Gestión Integral de Propiedades",
                    "Test-only price-on-request service.",
                    "Servicio de precio a solicitud solo para pruebas.",
                    None,
                    "USD",
                    0,
                    2,
                ),
                (
                    "srv_2_1",
                    "biz_caribe_fix",
                    "AC Diagnostic & Gas Recharge",
                    "Diagnóstico y Recarga de Aire Acondicionado",
                    "Test-only automotive AC service.",
                    "Servicio de aire acondicionado solo para pruebas.",
                    2800.0,
                    "DOP",
                    1,
                    1,
                ),
                (
                    "srv_2_2",
                    "biz_caribe_fix",
                    "Brake Pad Replacement & Rotor Polish",
                    "Cambio de Pastillas de Freno y Rectificado",
                    "Test-only brake service.",
                    "Servicio de frenos solo para pruebas.",
                    4500.0,
                    "DOP",
                    1,
                    2,
                ),
                (
                    "srv_2_3",
                    "biz_caribe_fix",
                    "Mobile Emergency Assistance",
                    "Asistencia de Emergencia a Domicilio",
                    "Test-only roadside service.",
                    "Servicio de carretera solo para pruebas.",
                    1500.0,
                    "DOP",
                    1,
                    3,
                ),
            ],
        )
        conn.commit()
    finally:
        conn.close()
