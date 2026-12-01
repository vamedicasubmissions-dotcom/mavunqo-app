"""Stateful, bilingual WhatsApp-first merchant onboarding.

This module collects operational storefront/workflow information only. It never
asks for bank account numbers, identity documents, contracts, or customer data.
Those items must use a separately approved secure portal workflow.
"""

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

from .db import get_connection
from .redaction import hash_phone_number, mask_phone_number, redact_text


START_WORDS = {"onboard", "onboarding", "register", "registrar", "registro", "empezar", "comenzar"}
PAUSE_WORDS = {"pause", "pausa", "pausar"}
RESUME_WORDS = {"resume", "continue", "continuar", "reanudar"}
STATUS_WORDS = {"status", "estado", "progreso"}
APPROVE_WORDS = {"approve", "approved", "aprobar", "aprobado", "confirm", "confirmar", "confirmado"}


BASE_QUESTIONS = [
    ("business_name", "What is the public name of your business?", "¿Cuál es el nombre público de su negocio?"),
    ("category", "What type of business is it?", "¿Qué tipo de negocio es?"),
    ("location", "What town and service area do you cover?", "¿En qué ciudad está y qué zona atiende?"),
    ("hours", "What days and hours are you open?", "¿Qué días y horarios está abierto?"),
    ("services", "List your main services or products and their current prices.", "Indique sus servicios o productos principales y sus precios actuales."),
    ("service_process", "Describe what normally happens from a customer request until the service is complete.", "Describa qué ocurre normalmente desde la solicitud del cliente hasta completar el servicio."),
    ("payment_methods", "Which payment methods do you accept? Do not send account numbers here.", "¿Qué métodos de pago acepta? No envíe números de cuenta por aquí."),
    ("customer_updates", "How do you currently confirm requests and update customers?", "¿Cómo confirma solicitudes y mantiene informado al cliente actualmente?"),
    ("owner_name", "What is the owner or authorized manager's name?", "¿Cuál es el nombre del propietario o gerente autorizado?"),
]


CATEGORY_PROMPTS = {
    "food": (
        "How do you handle preparation time, packaging, substitutions, pickup, and delivery?",
        "¿Cómo maneja tiempo de preparación, empaque, sustituciones, recogida y entrega?",
    ),
    "wellness": (
        "How do you manage appointments, practitioner qualifications, consent, sanitation, and mobile visits?",
        "¿Cómo maneja citas, cualificaciones, consentimiento, higiene y visitas a domicilio?",
    ),
    "lodging": (
        "How do you manage availability, check-in, deposits, house rules, cancellations, and guest support?",
        "¿Cómo maneja disponibilidad, entrada, depósitos, reglas, cancelaciones y atención al huésped?",
    ),
    "tours": (
        "How do you manage capacity, meeting points, weather, safety requirements, waivers, and cancellations?",
        "¿Cómo maneja cupos, puntos de encuentro, clima, seguridad, autorizaciones y cancelaciones?",
    ),
    "auto": (
        "How do you manage estimates, vehicle condition, parts approval, deposits, completion, and pickup?",
        "¿Cómo maneja cotizaciones, condición del vehículo, aprobación de piezas, depósitos, entrega y recogida?",
    ),
    "professional": (
        "How do you manage consultations, scope, required documents, confidentiality, approvals, and follow-up? Do not send confidential documents here.",
        "¿Cómo maneja consultas, alcance, documentos requeridos, confidencialidad, aprobaciones y seguimiento? No envíe documentos confidenciales por aquí.",
    ),
    "retail": (
        "How do you manage inventory, sizes or variants, holds, returns, pickup, and delivery?",
        "¿Cómo maneja inventario, tallas o variantes, reservas, devoluciones, recogida y entrega?",
    ),
    "general": (
        "What timing, approvals, handoffs, exceptions, and follow-up should MAVUNQO reproduce?",
        "¿Qué tiempos, aprobaciones, entregas, excepciones y seguimiento debe reproducir MAVUNQO?",
    ),
}


def _normalize_phone(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


@contextmanager
def _connection(db_path: str):
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


def _category_key(value: str) -> str:
    text = (value or "").lower()
    groups = [
        ("food", ("food", "restaurant", "restaurante", "comida", "cafe", "bar", "colmado")),
        ("wellness", ("massage", "masaje", "spa", "beauty", "belleza", "salon", "therapy", "terapia", "health", "salud")),
        ("lodging", ("hotel", "villa", "hostel", "lodging", "alojamiento", "rental", "hospedaje")),
        ("tours", ("tour", "excursion", "waterfall", "charcos", "catamaran", "activity", "actividad")),
        ("auto", ("auto", "car", "vehicle", "vehiculo", "mechanic", "mecanico", "dealer", "rent a car")),
        ("professional", ("legal", "law", "abogado", "account", "contable", "insurance", "seguro", "consult")),
        ("retail", ("retail", "tienda", "fashion", "ropa", "grocery", "market", "shop")),
    ]
    for key, terms in groups:
        if any(term in text for term in terms):
            return key
    return "general"


class WhatsAppOnboardingService:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _find_lead(self, conn, phone: str):
        normalized = _normalize_phone(phone)
        if not normalized:
            return None
        for row in conn.execute("SELECT id, phone, assigned_to FROM outreach_leads WHERE phone IS NOT NULL").fetchall():
            candidate = _normalize_phone(row["phone"])
            if candidate and (candidate == normalized or candidate[-10:] == normalized[-10:]):
                return row
        return None

    def _active_session(self, conn, phone_hash: str):
        return conn.execute(
            """
            SELECT * FROM merchant_onboarding_sessions
            WHERE phone_hash = ? AND status IN ('active', 'paused', 'awaiting_approval', 'needs_rep_review')
            ORDER BY created_at DESC LIMIT 1
            """,
            (phone_hash,),
        ).fetchone()

    def has_active_session(self, phone: str) -> bool:
        with _connection(self.db_path) as conn:
            return self._active_session(conn, hash_phone_number(phone)) is not None

    def should_handle(self, phone: str, text: str) -> bool:
        first = (text or "").strip().lower().split(" ", 1)[0]
        return first in START_WORDS | PAUSE_WORDS | RESUME_WORDS | STATUS_WORDS | APPROVE_WORDS or self.has_active_session(phone)

    def _log(self, conn, session_id: str, direction: str, text: str, delivery_status: str = "recorded"):
        conn.execute(
            """
            INSERT INTO merchant_onboarding_messages
                (id, session_id, direction, redacted_text, delivery_status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (f"wom_{uuid.uuid4().hex[:12]}", session_id, direction, redact_text(text), delivery_status),
        )

    def _question(self, step: int, answers: Dict[str, Any], lang: str):
        if step < len(BASE_QUESTIONS):
            field, en, es = BASE_QUESTIONS[step]
            return field, (es if lang == "es" else en)
        key = _category_key(answers.get("category", ""))
        en, es = CATEGORY_PROMPTS[key]
        return "category_workflow", (es if lang == "es" else en)

    def _summary(self, answers: Dict[str, Any], lang: str) -> str:
        labels = {
            "business_name": ("Business", "Negocio"),
            "category": ("Category", "Categoría"),
            "location": ("Location/service area", "Ubicación/zona"),
            "hours": ("Hours", "Horario"),
            "services": ("Services and prices", "Servicios y precios"),
            "service_process": ("Current process", "Proceso actual"),
            "payment_methods": ("Payment methods", "Métodos de pago"),
            "customer_updates": ("Customer updates", "Actualizaciones al cliente"),
            "owner_name": ("Authorized person", "Persona autorizada"),
            "category_workflow": ("Industry workflow", "Flujo de la industria"),
        }
        lines = []
        for field, _en, _es in BASE_QUESTIONS:
            pair = labels[field]
            lines.append(f"• {pair[1] if lang == 'es' else pair[0]}: {answers.get(field, '')}")
        pair = labels["category_workflow"]
        lines.append(f"• {pair[1] if lang == 'es' else pair[0]}: {answers.get('category_workflow', '')}")
        return "\n".join(lines)

    def _missing_fields(self, answers: Dict[str, Any]) -> List[str]:
        fields = [field for field, _en, _es in BASE_QUESTIONS] + ["category_workflow"]
        return [field for field in fields if not str(answers.get(field, "")).strip()]

    def _response(self, conn, session, text: str, status: Optional[str] = None) -> Dict[str, Any]:
        self._log(conn, session["id"], "outbound", text)
        conn.commit()
        return {
            "handled": True,
            "session_id": session["id"],
            "status": status or session["status"],
            "progress": session["current_step"],
            "response": text,
        }

    def handle_message(self, phone: str, text: str, language: str = "es") -> Dict[str, Any]:
        clean = (text or "").strip()
        command = clean.lower().split(" ", 1)[0]
        phone_hash = hash_phone_number(phone)
        language = language if language in {"en", "es", "fr"} else "es"

        with _connection(self.db_path) as conn:
            session = self._active_session(conn, phone_hash)

            if command in START_WORDS and not session:
                lead = self._find_lead(conn, phone)
                session_id = f"wos_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    """
                    INSERT INTO merchant_onboarding_sessions
                        (id, phone_hash, phone_masked, lead_id, assigned_rep_id, language, status,
                         current_step, missing_fields_json, next_reminder_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'active', 0, ?, ?)
                    """,
                    (
                        session_id, phone_hash, mask_phone_number(phone),
                        lead["id"] if lead else None, lead["assigned_to"] if lead else None,
                        language, json.dumps(self._missing_fields({})),
                        (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
                    ),
                )
                session = conn.execute("SELECT * FROM merchant_onboarding_sessions WHERE id = ?", (session_id,)).fetchone()
                field, question = self._question(0, {}, language)
                intro = (
                    "Bienvenido al registro de MAVUNQO. Guardamos su progreso. No envíe datos bancarios, documentos de identidad ni información privada de clientes aquí.\n\n"
                    if language == "es" else
                    "Welcome to MAVUNQO onboarding. Your progress is saved. Do not send bank details, identity documents, or private customer information here.\n\n"
                )
                self._log(conn, session_id, "inbound", clean)
                return self._response(conn, session, intro + question)

            if not session:
                return {"handled": False}

            self._log(conn, session["id"], "inbound", clean)
            lang = session["language"]

            if command in PAUSE_WORDS:
                conn.execute("UPDATE merchant_onboarding_sessions SET status='paused', updated_at=CURRENT_TIMESTAMP WHERE id=?", (session["id"],))
                msg = "Registro pausado. Escriba CONTINUAR cuando esté listo." if lang == "es" else "Onboarding paused. Reply CONTINUE when ready."
                return self._response(conn, session, msg, "paused")

            if command in RESUME_WORDS:
                conn.execute("UPDATE merchant_onboarding_sessions SET status='active', updated_at=CURRENT_TIMESTAMP WHERE id=?", (session["id"],))
                answers = json.loads(session["answers_json"] or "{}")
                _field, question = self._question(session["current_step"], answers, lang)
                return self._response(conn, session, question, "active")

            if command in STATUS_WORDS:
                total = len(BASE_QUESTIONS) + 1
                msg = (f"Progreso: {session['current_step']} de {total}." if lang == "es" else f"Progress: {session['current_step']} of {total}.")
                return self._response(conn, session, msg)

            if session["status"] == "paused":
                msg = "El registro está pausado. Escriba CONTINUAR." if lang == "es" else "Onboarding is paused. Reply CONTINUE."
                return self._response(conn, session, msg)

            if session["status"] == "awaiting_approval":
                if command in APPROVE_WORDS:
                    conn.execute(
                        """
                        UPDATE merchant_onboarding_sessions
                        SET status='submitted', owner_approved=1, submitted_at=CURRENT_TIMESTAMP,
                            next_reminder_at=NULL, updated_at=CURRENT_TIMESTAMP
                        WHERE id=?
                        """,
                        (session["id"],),
                    )
                    msg = (
                        "Gracias. Su información fue enviada para revisión de MAVUNQO. Su representante le contactará si falta algo."
                        if lang == "es" else
                        "Thank you. Your information was submitted for MAVUNQO review. Your representative will contact you if anything is missing."
                    )
                    return self._response(conn, session, msg, "submitted")
                msg = "Revise el resumen y escriba APROBAR, o envíe la corrección necesaria." if lang == "es" else "Review the summary and reply APPROVE, or send the correction needed."
                return self._response(conn, session, msg)

            if len(clean) < 2:
                _field, question = self._question(session["current_step"], json.loads(session["answers_json"] or "{}"), lang)
                prefix = "Necesito un poco más de información. " if lang == "es" else "I need a little more information. "
                return self._response(conn, session, prefix + question)

            answers = json.loads(session["answers_json"] or "{}")
            field, _question = self._question(session["current_step"], answers, lang)
            answers[field] = redact_text(clean)
            next_step = session["current_step"] + 1

            if field == "category":
                category = _category_key(clean)
            else:
                category = session["category_key"]

            total = len(BASE_QUESTIONS) + 1
            if next_step >= total:
                summary = self._summary(answers, lang)
                conn.execute(
                    """
                    UPDATE merchant_onboarding_sessions
                    SET answers_json=?, category_key=?, current_step=?, status='awaiting_approval',
                        workflow_summary=?, missing_fields_json='[]', next_reminder_at=?, updated_at=CURRENT_TIMESTAMP
                    WHERE id=?
                    """,
                    (
                        json.dumps(answers, ensure_ascii=False), category, next_step, summary,
                        (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(), session["id"],
                    ),
                )
                heading = "Resumen para aprobar:" if lang == "es" else "Summary for approval:"
                instruction = "Responda APROBAR si está correcto." if lang == "es" else "Reply APPROVE if this is correct."
                refreshed = conn.execute("SELECT * FROM merchant_onboarding_sessions WHERE id=?", (session["id"],)).fetchone()
                return self._response(conn, refreshed, f"{heading}\n{summary}\n\n{instruction}", "awaiting_approval")

            conn.execute(
                """
                UPDATE merchant_onboarding_sessions
                SET answers_json=?, category_key=?, current_step=?, status='active',
                    missing_fields_json=?, next_reminder_at=?, last_message_at=CURRENT_TIMESTAMP,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
                """,
                (
                    json.dumps(answers, ensure_ascii=False), category, next_step,
                    json.dumps(self._missing_fields(answers)),
                    (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(), session["id"],
                ),
            )
            _next_field, next_question = self._question(next_step, answers, lang)
            refreshed = conn.execute("SELECT * FROM merchant_onboarding_sessions WHERE id=?", (session["id"],)).fetchone()
            return self._response(conn, refreshed, next_question, "active")

    def list_due_reminders(self, limit: int = 50) -> List[Dict[str, Any]]:
        now = datetime.now(timezone.utc).isoformat()
        with _connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT s.id, s.phone_masked, s.assigned_rep_id, s.language, s.current_step,
                       s.reminder_count, s.answers_json, s.missing_fields_json, l.phone AS destination_phone
                FROM merchant_onboarding_sessions s
                LEFT JOIN outreach_leads l ON l.id = s.lead_id
                WHERE s.status IN ('active', 'awaiting_approval')
                  AND s.next_reminder_at IS NOT NULL AND s.next_reminder_at <= ?
                  AND s.reminder_count < 2
                ORDER BY s.next_reminder_at ASC LIMIT ?
                """,
                (now, limit),
            ).fetchall()
            reminders = []
            for row in rows:
                item = dict(row)
                answers = json.loads(item.pop("answers_json") or "{}")
                _field, question = self._question(item["current_step"], answers, item["language"])
                prefix = "Recordatorio de MAVUNQO: " if item["language"] == "es" else "MAVUNQO reminder: "
                item["reminder_text"] = prefix + question
                reminders.append(item)
            return reminders

    def mark_reminder_sent(self, session_id: str):
        with _connection(self.db_path) as conn:
            row = conn.execute("SELECT reminder_count FROM merchant_onboarding_sessions WHERE id=?", (session_id,)).fetchone()
            if not row:
                raise ValueError("Onboarding session not found")
            count = row["reminder_count"] + 1
            status = "needs_rep_review" if count >= 2 else "active"
            next_at = None if count >= 2 else (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
            conn.execute(
                "UPDATE merchant_onboarding_sessions SET reminder_count=?, status=?, next_reminder_at=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (count, status, next_at, session_id),
            )
            conn.commit()
