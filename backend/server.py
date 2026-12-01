"""
Mavunqo Phase 1 - HTTP Server & REST API.
Endpoints:
- GET /api/categories
- GET /api/locations
- GET /api/businesses (search: q, category, location)
- GET /api/businesses/{slug} (public business profile & services)
- POST /api/businesses/register (submit application, optional RNC, pending status)
- POST /api/contact (submit contact request)
- POST /api/auth/login (admin & business owner login)
- GET /api/auth/me (current user profile)
- Admin Endpoints:
  - GET /api/admin/applications (list pending/all applications)
  - POST /api/admin/applications/{id}/approve
  - POST /api/admin/applications/{id}/reject
  - GET /api/admin/analytics
- Owner Endpoints (Authenticated owner):
  - GET /api/owner/businesses
  - PUT /api/owner/businesses/{id}
  - GET /api/owner/businesses/{id}/contacts
- Static Frontend File Serving:
  - / -> frontend/index.html (Directory & Search)
  - /b/{slug} -> frontend/storefront.html (Hosted Storefront / Profile)
  - /register -> frontend/register.html (Business Onboarding)
  - /login -> frontend/login.html (Owner/Admin Sign In)
  - /dashboard -> frontend/dashboard.html (Owner Dashboard)
  - /admin -> frontend/admin.html (Admin Moderation)
  - /assets/* -> static files
"""
import http.server
import socketserver
import json
import os
import time
import hmac
import urllib.parse
from .db import init_db
from .auth import hash_password, verify_password, generate_token, verify_token
from .service import MavunqoService
from .whatsapp_gateway import (
    WhatsAppCloudClient,
    verify_webhook_signature,
    record_and_check_idempotency,
    process_inbound_opt_keywords,
)
from .whatsapp_bot import WhatsAppOrderBot
from .whatsapp_onboarding import WhatsAppOnboardingService
from .whatsapp_ordering_service import WhatsAppOrderingService
from .security_monitor import SecurityMonitor
from .tokens_and_attribution import build_merchant_qr_link, generate_attribution_signature

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("MAVUNQO_DB_PATH", "").strip() or os.path.join(BASE_DIR, "mavunqo.db")
if os.path.dirname(DB_PATH):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

service = MavunqoService(DB_PATH)
wa_service = WhatsAppOrderingService(DB_PATH)
wa_bot = WhatsAppOrderBot(DB_PATH)
wa_onboarding = WhatsAppOnboardingService(DB_PATH)
wa_cloud = WhatsAppCloudClient()
security_monitor = SecurityMonitor(DB_PATH)

class MavunqoRequestHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Enable CORS for local dev / API calls + core security headers
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        clean_path = getattr(self, "path", "").split("?")[0]
        if clean_path == "/frontend/sw.js":
            self.send_header("Service-Worker-Allowed", "/")
        if clean_path.endswith((".js", ".css", ".html")) or clean_path == "/":
            self.send_header("Cache-Control", "no-cache, must-revalidate")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def get_auth_user(self):
        auth_header = self.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
            return verify_token(token)
        return None

    def read_json_body(self):
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            return {}
        body = self.rfile.read(content_length)
        return json.loads(body.decode("utf-8"))

    def send_json(self, data, status=200):
        req_start = getattr(self, "_req_start", None)
        elapsed_ms = (time.time() - req_start) * 1000.0 if req_start else 0.0
        security_monitor.record_request(status, elapsed_ms)
        body = json.dumps(data, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file_response(self, file_path, content_type="text/html; charset=utf-8"):
        if not os.path.isfile(file_path):
            self.send_error(404, "Page Not Found")
            return
        file_size = os.path.getsize(file_path)
        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            try:
                byte_range = range_header.replace("bytes=", "").split(",")[0].strip()
                start_str, end_str = byte_range.split("-", 1)
                start = int(start_str) if start_str else 0
                end = int(end_str) if end_str else file_size - 1
                end = min(end, file_size - 1)
                if start > end or start >= file_size:
                    self.send_error(416, "Requested Range Not Satisfiable")
                    return
                length = end - start + 1
                with open(file_path, "rb") as f:
                    f.seek(start)
                    chunk = f.read(length)
                self.send_response(206)
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                self.wfile.write(chunk)
                return
            except Exception:
                pass
        with open(file_path, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self._req_start = time.time()
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # 0. Health / Keep-Alive Ping Route
        if path in ("/ping", "/health"):
            return self.send_json({"status": "ok", "service": "mavunqo"})

        # 1. API Routes
        if path == "/api/delivery/capacity":
            loc_id = query.get("location", ["loc_sosua"])[0]
            return self.send_json(service.get_delivery_capacity(loc_id))

        if path == "/api/categories":
            return self.send_json(service.get_categories())

        if path == "/api/locations":
            return self.send_json(service.get_locations())

        if path == "/api/businesses":
            q = query.get("q", [""])[0]
            cat = query.get("category", [""])[0]
            loc = query.get("location", [""])[0]
            lang = query.get("lang", ["en"])[0]
            return self.send_json(service.search_businesses(q=q, category_id=cat, location_id=loc, lang=lang))

        if path.startswith("/api/businesses/"):
            slug = path.replace("/api/businesses/", "").strip("/")
            biz = service.get_business_by_slug(slug, require_approved=True)
            if not biz:
                return self.send_json({"error": "Business not found or pending approval"}, 404)
            return self.send_json(biz)

        if path == "/api/auth/me":
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            return self.send_json(user)

        # Admin Routes
        if path == "/api/admin/applications":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            status = query.get("status", [None])[0]
            return self.send_json(service.get_admin_applications(status=status))

        if path == "/api/admin/analytics":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            return self.send_json(service.get_admin_analytics())

        if path == "/api/admin/settings":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            return self.send_json(service.get_platform_settings())

        if path == "/api/admin/security-alerts":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            conn = service.get_connection()
            try:
                audits = [dict(r) for r in conn.execute(
                    "SELECT id, actor_id, action, target_type, target_id, created_at FROM audit_events ORDER BY created_at DESC LIMIT 15"
                ).fetchall()]
                exc = [dict(r) for r in conn.execute(
                    """SELECT id, requester_id AS actor_id, reason,
                              'order' AS target_type, order_id AS target_id,
                              accessed_at AS created_at
                       FROM exceptional_access_logs
                       ORDER BY accessed_at DESC LIMIT 10"""
                ).fetchall()]
                missing_imgs = conn.execute(
                    "SELECT COUNT(*) FROM menu_items WHERE image_url IS NULL OR TRIM(image_url) = ''"
                ).fetchone()[0]
            finally:
                conn.close()
            return self.send_json({
                "recent_audits": audits,
                "exceptional_access": exc,
                "missing_images_count": missing_imgs,
                "security_threats": security_monitor.get_recent_security_events(limit=20),
                "alert_config": security_monitor.get_alert_config(),
                "server_health": security_monitor.get_server_health(),
            })

        if path == "/api/admin/promo-audience":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            days = int(query.get("days", ["14"])[0] or 14)
            biz_id = (query.get("business_id", [None])[0] or "").strip() or None
            loc_id = (query.get("location_id", [None])[0] or "").strip() or None
            try:
                return self.send_json(service.get_promo_audience(
                    user["uid"], window_days=days, business_id=biz_id, location_id=loc_id
                ))
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Owner Routes
        if path == "/api/owner/businesses":
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            return self.send_json(service.get_owner_businesses(user["uid"]))

        if path.startswith("/api/owner/businesses/") and path.endswith("/contacts"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            try:
                return self.send_json(service.get_business_contact_requests(user["uid"], biz_id))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)

        # Phase 2 Restaurant Ordering Endpoints
        if path.startswith("/api/restaurants/") and path.endswith("/menu"):
            parts = path.split("/")
            slug_or_id = parts[3]
            try:
                return self.send_json(service.get_restaurant_menu(slug_or_id))
            except Exception as e:
                return self.send_json({"error": str(e)}, 404)

        if path.startswith("/api/orders/status"):
            query = urllib.parse.parse_qs(parsed.query)
            token = query.get("token", [""])[0]
            try:
                return self.send_json(service.get_order_by_token(token))
            except Exception as e:
                return self.send_json({"error": str(e)}, 404)

        if path.startswith("/api/owner/businesses/") and path.endswith("/catalog"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            try:
                return self.send_json(service.get_merchant_catalog_items(user["uid"], biz_id))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/owner/businesses/") and path.endswith("/orders"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            try:
                return self.send_json(service.get_merchant_orders(user["uid"], biz_id))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/owner/businesses/") and path.endswith("/fee-statement"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            try:
                return self.send_json(service.get_merchant_fee_statement(user["uid"], biz_id))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Multi-Vertical / Hospitality Endpoints
        if path.startswith("/api/hospitality/") and path.endswith("/units"):
            parts = path.split("/")
            slug_or_id = parts[3]
            try:
                return self.send_json(service.get_lodging_units(slug_or_id))
            except Exception as e:
                return self.send_json({"error": str(e)}, 404)

        if path.startswith("/api/owner/businesses/") and path.endswith("/reservations"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            try:
                return self.send_json(service.get_staff_reservations(user["uid"], biz_id))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/owner/businesses/") and path.endswith("/plan"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            try:
                return self.send_json({"subscription": service.get_business_subscription(user["uid"], biz_id)})
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Order In-App Masked Chat Messages (GET)
        if path == "/api/orders/messages":
            query_params = urllib.parse.parse_qs(parsed.query)
            token = query_params.get("token", [""])[0]
            order_id = query_params.get("order_id", [""])[0]
            try:
                return self.send_json(service.get_order_messages(order_id=order_id, status_token=token))
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # AI Concierge Endpoint (GET)
        if path == "/api/concierge":
            client_ip = self.client_address[0] if self.client_address else "unknown"
            ok_rate, rate_err = security_monitor.check_rate_limit(client_ip, path, max_hits=30, window_sec=60)
            if not ok_rate:
                return self.send_json({"error": rate_err}, 429)
            query_params = urllib.parse.parse_qs(parsed.query)
            q = query_params.get("q", [""])[0]
            lang = query_params.get("lang", ["en"])[0]
            role = query_params.get("role", ["customer"])[0]
            slug = query_params.get("slug", [""])[0]
            ok_safe, safe_err = security_monitor.inspect_payload(client_ip, path, q)
            if not ok_safe:
                return self.send_json({"error": safe_err}, 403)
            return self.send_json(service.ask_ai_concierge(q, lang, role, slug=slug))

        if path == "/api/plans":
            return self.send_json(service.list_saas_plans())

        if path == "/api/admin/sales-reps":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden"}, 403)
            return self.send_json(service.list_sales_rep_payouts())

        # WhatsApp Webhook Challenge Verification (GET)
        if path == "/api/whatsapp/webhook":
            hub_mode = query.get("hub.mode", [""])[0]
            hub_challenge = query.get("hub.challenge", [""])[0]
            hub_token = query.get("hub.verify_token", [""])[0]
            expected_token = os.environ.get("MAVUNQO_WA_VERIFY_TOKEN", "").strip()
            if not expected_token:
                return self.send_json({"error": "WhatsApp webhook is not configured"}, 503)
            if hub_mode == "subscribe" and hmac.compare_digest(hub_token, expected_token):
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(hub_challenge.encode("utf-8"))
                return
            return self.send_json({"error": "Forbidden"}, 403)

        # Secure Single-Use Order Checkout Details (GET)
        if path == "/api/orders/secure-checkout":
            token = query.get("token", [""])[0]
            with service.get_connection() as conn:
                tok_row = conn.execute(
                    "SELECT * FROM secure_order_tokens WHERE token = ? AND status = 'active'",
                    (token,)
                ).fetchone()
                if not tok_row:
                    return self.send_json({"error": "Invalid or revoked checkout token"}, 404)
                if tok_row["expires_at"] < int(time.time()):
                    return self.send_json({"error": "Checkout link has expired"}, 410)
                
                biz = conn.execute("SELECT * FROM businesses WHERE id = ?", (tok_row["business_id"],)).fetchone()
                return self.send_json({
                    "token": token,
                    "business": {
                        "id": biz["id"],
                        "name": biz["trading_name"],
                        "cash_only": bool(biz["cash_only"]),
                        "delivery_enabled": bool(biz["delivery_enabled"])
                    },
                    "expires_at": tok_row["expires_at"]
                })

        # Merchant Operational Dashboard Orders (GET)
        if path.startswith("/api/merchant/dashboard/orders"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            biz_id = query.get("business_id", [""])[0]
            status_filter = query.get("status", [""])[0]
            try:
                orders = wa_service.get_merchant_operational_orders(user["uid"], biz_id, status_filter)
                return self.send_json(orders)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Privacy-Sanitized CSV Export (GET)
        if path.startswith("/api/merchant/export/orders"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            biz_id = query.get("business_id", [""])[0]
            try:
                csv_data = wa_service.generate_sanitized_csv_export(user["uid"], biz_id)
                body = csv_data.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="orders_{biz_id}.csv"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # 2. Frontend Page Routes
        if path == "/" or path == "/index.html":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "index.html"))


        # --- Phase 2: Merchant Request Automation & Dispatch Endpoints (GET) ---
        if path == "/api/requests/status":
            token = query.get("token", [""])[0]
            req = service.get_merchant_request_by_token(token, is_merchant=False)
            if not req:
                return self.send_json({"error": "Request not found or invalid token"}, 404)
            return self.send_json(req)

        if path == "/api/requests/merchant":
            token = query.get("token", [""])[0]
            req = service.get_merchant_request_by_token(token, is_merchant=True)
            if not req:
                return self.send_json({"error": "Request not found or invalid merchant token"}, 404)
            return self.send_json(req)

        if path.startswith("/api/owner/businesses/") and path.endswith("/requests"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            with service.get_connection() as conn:
                if not service.verify_business_ownership(user["uid"], biz_id):
                    return self.send_json({"error": "Access denied"}, 403)
                rows = conn.execute("""
                    SELECT r.*, COUNT(o.id) as offers_count
                    FROM merchant_requests r
                    LEFT JOIN request_offers o ON r.id = o.request_id
                    WHERE r.business_id = ?
                    GROUP BY r.id
                    ORDER BY r.created_at DESC
                """, (biz_id,)).fetchall()
                return self.send_json([dict(r) for r in rows])

        if path == "/api/customer/pins":
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            return self.send_json(service.get_customer_saved_pins(user["uid"]))

        if path == "/api/dispatcher/queue":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            return self.send_json(service.get_dispatcher_queue())

        if path == "/api/dispatcher/driver-earnings":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            return self.send_json(service.get_driver_earnings(query.get("status", [None])[0]))

        if path == "/api/dispatcher/merchant-settlements":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            return self.send_json(service.get_merchant_clearinghouse_settlements())

        if path == "/api/dispatcher/check-bank-emails":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            from .payment_monitor import check_inbox_for_bank_deposits
            inbox_res = check_inbox_for_bank_deposits()
            deposits = inbox_res.get("deposits", [])
            order_matches = {}

            with service.get_connection() as conn:
                unverified = conn.execute("""
                    SELECT id, order_number, payment_method, total
                    FROM orders
                    WHERE payment_method IN ('zelle', 'transfer', 'wise')
                      AND (payment_verified = 0 OR payment_verified IS NULL)
                      AND status NOT IN ('cancelled', 'declined')
                """).fetchall()

            for o in unverified:
                total_dop = float(o["total"] or 0.0)
                expected_usd = round(total_dop / 60.0, 2)
                matched_dep = None
                for dep in deposits:
                    if o["payment_method"] == "zelle":
                        if any(abs(amt - expected_usd) <= 0.05 for amt in dep.get("usd_amounts", [])):
                            matched_dep = dep
                            break
                    elif o["payment_method"] == "transfer":
                        if any(abs(amt - total_dop) <= 1.0 for amt in dep.get("dop_amounts", [])):
                            matched_dep = dep
                            break
                    elif o["payment_method"] == "wise":
                        if any(abs(amt - expected_usd) <= 0.05 for amt in dep.get("usd_amounts", [])) or any(abs(amt - total_dop) <= 1.0 for amt in dep.get("dop_amounts", [])):
                            matched_dep = dep
                            break

                order_matches[o["id"]] = {
                    "order_number": o["order_number"],
                    "payment_method": o["payment_method"],
                    "expected_usd": expected_usd,
                    "expected_dop": total_dop,
                    "matched": bool(matched_dep),
                    "matched_subject": matched_dep["subject"] if matched_dep else None,
                }

            inbox_res["order_matches"] = order_matches
            return self.send_json(inbox_res)

        if path == "/api/driver/jobs":
            driver_id = query.get("driver_id", [""])[0]
            if not driver_id:
                return self.send_json({"error": "Driver ID required"}, 400)
            return self.send_json(service.get_driver_active_jobs(driver_id))

        if path.startswith("/b/"):
            # Hosted storefront / profile route
            return self.send_file_response(os.path.join(FRONTEND_DIR, "storefront.html"))

        if path == "/order/status":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "order_status.html"))

        if path == "/request/status":
            return self.serve_file(os.path.join(FRONTEND_DIR, "request_status.html"), "text/html")

        if path == "/request/merchant":
            return self.serve_file(os.path.join(FRONTEND_DIR, "request_merchant.html"), "text/html")

        if path == "/dispatcher":
            return self.serve_file(os.path.join(FRONTEND_DIR, "dispatcher.html"), "text/html")

        if path == "/driver" or path == "/driver/app":
            return self.serve_file(os.path.join(FRONTEND_DIR, "driver.html"), "text/html")

        if path == "/orders":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "orders.html"))

        if path == "/staff":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "staff.html"))

        if path == "/outreach":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "outreach.html"))

        if path == "/api/outreach/leads":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Staff or Admin required"}, 403)
            st_filter = query.get("status", [None])[0]
            return self.send_json({"leads": service.list_outreach_leads(user["uid"], status=st_filter)})

        if path == "/register":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "register.html"))

        if path == "/login":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "login.html"))

        if path == "/dashboard":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "dashboard.html"))

        if path == "/merchant/ops" or path == "/merchant/orders":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "merchant_ops.html"))

        if path == "/order/checkout":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "checkout.html"))

        if path == "/whatsapp" or path == "/whatsapp/simulator":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "whatsapp_simulator.html"))

        if path == "/admin":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "admin.html"))

        if path == "/legal-demo":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "legal-demo.html"))

        if path == "/mockup":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "mockup.html"))

        if path == "/production" or path == "/production-package":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "production_package.html"))

        if path == "/tours-preview":
            return self.send_file_response(os.path.join(FRONTEND_DIR, "tours_preview.html"))

        # Assets or static files
        if path.startswith("/assets/") or path.startswith("/frontend/"):
            rel_path = path.lstrip("/")
            full_path = os.path.join(BASE_DIR, rel_path)
            content_type = "text/plain"
            if full_path.endswith(".css"):
                content_type = "text/css"
            elif full_path.endswith(".js"):
                content_type = "application/javascript"
            elif full_path.endswith(".html"):
                content_type = "text/html; charset=utf-8"
            elif full_path.endswith(".mp4"):
                content_type = "video/mp4"
            elif full_path.endswith(".webm"):
                content_type = "video/webm"
            elif full_path.endswith(".jpg") or full_path.endswith(".jpeg"):
                content_type = "image/jpeg"
            elif full_path.endswith(".png"):
                content_type = "image/png"
            elif full_path.endswith(".webp"):
                content_type = "image/webp"
            elif full_path.endswith(".gif"):
                content_type = "image/gif"
            elif full_path.endswith(".svg"):
                content_type = "image/svg+xml"
            elif full_path.endswith(".json") or full_path.endswith(".webmanifest"):
                content_type = "application/json"
            return self.send_file_response(full_path, content_type)

        return self.send_error(404, "Not Found")

    def do_POST(self):
        self._req_start = time.time()
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        # Photo Upload endpoint for clothing/food catalog & storefronts
        if path == "/api/upload":
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            data = self.read_json_body()
            data_url = data.get("image", "")
            filename = data.get("filename", "upload.jpg")
            if not data_url:
                return self.send_json({"error": "No image data provided"}, 400)

            import base64
            import uuid
            try:
                if "," in data_url:
                    header, base64_data = data_url.split(",", 1)
                else:
                    base64_data = data_url

                raw_bytes = base64.b64decode(base64_data)
                ext = ".jpg"
                if "png" in filename.lower() or "png" in data_url[:30]:
                    ext = ".png"
                elif "webp" in filename.lower() or "webp" in data_url[:30]:
                    ext = ".webp"

                unique_name = f"photo_{uuid.uuid4().hex[:12]}{ext}"
                save_dir = os.path.join(FRONTEND_DIR, "uploads")
                os.makedirs(save_dir, exist_ok=True)
                target_path = os.path.join(save_dir, unique_name)
                with open(target_path, "wb") as img_f:
                    img_f.write(raw_bytes)

                public_url = f"/frontend/uploads/{unique_name}"
                return self.send_json({"url": public_url, "filename": unique_name}, 201)
            except Exception as e:
                return self.send_json({"error": f"Failed to process image: {str(e)}"}, 400)

        # 1. Login

        # --- Phase 2: Merchant Request Automation & Dispatch Endpoints (POST) ---
        if path == "/api/interest":
            data = self.read_json_body()
            try:
                res = service.register_business_interest(
                    business_id=data.get("business_id", ""),
                    customer_contact=data.get("customer_contact", ""),
                    customer_name=data.get("customer_name", ""),
                    interest_note=data.get("interest_note", ""),
                    source_url=data.get("source_url", "")
                )
                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/outreach/leads":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Staff or Admin required"}, 403)
            data = self.read_json_body()
            try:
                return self.send_json(service.create_outreach_lead(user["uid"], data), 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/outreach/leads/") and path.endswith("/log-call"):
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Staff or Admin required"}, 403)
            lead_id = path.split("/")[4]
            data = self.read_json_body()
            try:
                return self.send_json(service.log_outreach_call(
                    user["uid"],
                    lead_id,
                    status=data.get("status", "called"),
                    notes=data.get("notes", ""),
                    next_followup_at=data.get("next_followup_at"),
                ))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/requests":
            data = self.read_json_body()
            try:
                res = service.create_merchant_request(data)
                try:
                    import threading
                    from .payment_monitor import send_merchant_new_order_alert
                    with service.get_connection() as conn:
                        brow = conn.execute(
                            "SELECT trading_name, COALESCE(NULLIF(alert_email, ''), NULLIF(public_email, '')) AS alert_dest FROM businesses WHERE id = ?",
                            (data.get("business_id", ""),)
                        ).fetchone()
                    if brow:
                        threading.Thread(
                            target=send_merchant_new_order_alert,
                            args=({
                                "kind": "BOOKING",
                                "ref_number": res.get("request_number"),
                                "business_id": data.get("business_id", ""),
                                "business_name": brow["trading_name"],
                                "merchant_email": brow["alert_dest"],
                                "summary": f"{data.get('service_mode', 'in_shop')} - {(data.get('request_text') or '')[:140]}",
                            }, DB_PATH),
                            daemon=True
                        ).start()
                except Exception:
                    pass
                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/requests/respond":
            data = self.read_json_body()
            token = data.get("token", "")
            action = data.get("action", "") # accept, suggest_change, decline
            try:
                res = service.merchant_respond_to_request(
                    token=token,
                    action=action,
                    price=data.get("price"),
                    currency=data.get("currency", "DOP"),
                    offered_time=data.get("offered_time"),
                    notes=data.get("notes")
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/requests/offer/respond":
            data = self.read_json_body()
            status_token = data.get("status_token", "")
            offer_id = data.get("offer_id", "")
            action = data.get("action", "") # accept, reject
            try:
                res = service.customer_respond_to_offer(
                    status_token=status_token,
                    offer_id=offer_id,
                    action=action
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/owner/businesses/request-settings":
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            data = self.read_json_body()
            try:
                res = service.update_merchant_request_settings(
                    user_id=user["uid"],
                    business_id=data.get("business_id", ""),
                    requests_enabled=bool(data.get("requests_enabled")),
                    whatsapp_consent=data.get("whatsapp_alerts_consent"),
                    whatsapp_phone=data.get("whatsapp_alerts_phone"),
                    action_label_en=data.get("action_label_en"),
                    action_label_es=data.get("action_label_es")
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/customer/pins":
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            data = self.read_json_body()
            try:
                res = service.save_customer_pin(
                    user_id=user["uid"],
                    label=data.get("label", "My Location"),
                    lat=float(data.get("lat")),
                    lng=float(data.get("lng")),
                    entrance_note=data.get("entrance_note", ""),
                    set_default=bool(data.get("set_default", True))
                )
                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/assign":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            data = self.read_json_body()
            try:
                res = service.assign_delivery_driver(
                    order_id=data.get("order_id", ""),
                    driver_id=data.get("driver_id", ""),
                    dispatcher_id=user["uid"]
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/delivery-review":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            data = self.read_json_body()
            try:
                return self.send_json(service.review_long_delivery(
                    order_id=data.get("order_id", ""), dispatcher_id=user["uid"],
                    approved=bool(data.get("approved", False)), notes=data.get("notes")
                ))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/driver-earnings/waiting":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            data = self.read_json_body()
            try:
                return self.send_json(service.adjust_driver_waiting_pay(
                    order_id=data.get("order_id", ""), dispatcher_id=user["uid"],
                    waiting_minutes=int(data.get("waiting_minutes", 0)), notes=data.get("notes")
                ))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/driver-earnings/pay":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            data = self.read_json_body()
            try:
                return self.send_json(service.mark_driver_earning_paid(
                    order_id=data.get("order_id", ""), dispatcher_id=user["uid"], notes=data.get("notes")
                ))
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/driver/verify-pin":
            data = self.read_json_body()
            try:
                res = service.verify_driver_pin(
                    driver_id=data.get("driver_id", ""),
                    pin_code=data.get("pin_code", "")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/driver/collect-cash":
            data = self.read_json_body()
            try:
                res = service.record_driver_cash_collection(
                    order_id=data.get("order_id", ""),
                    driver_id=data.get("driver_id", ""),
                    amount_collected=float(data.get("amount_collected", 0)),
                    notes=data.get("notes"),
                    pin_code=data.get("pin_code")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/rain-mode":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            data = self.read_json_body()
            try:
                res = service.set_rain_mode(
                    user_id=user["uid"],
                    location_id=data.get("location_id", "loc_sosua"),
                    rain_mode_active=bool(data.get("rain_mode_active", False))
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/verify-payment":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            data = self.read_json_body()
            try:
                res = service.verify_order_payment(
                    order_id=data.get("order_id", ""),
                    dispatcher_id=user["uid"],
                    source=data.get("source", "dispatcher_manual")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/cash-handoff":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Receiver role required"}, 403)
            data = self.read_json_body()
            try:
                res = service.record_cash_handoff_and_reconciliation(
                    driver_id=data.get("driver_id", ""),
                    receiver_id=user["uid"],
                    order_ids=data.get("order_ids", []),
                    total_driver_reported=float(data.get("total_driver_reported", 0)),
                    total_receiver_counted=float(data.get("total_receiver_counted", 0)),
                    notes=data.get("notes")
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/dispatcher/merchant-settlements/payout":
            user = self.get_auth_user()
            if not user or user.get("role") not in ("admin", "manager", "staff"):
                return self.send_json({"error": "Forbidden: Dispatcher role required"}, 403)
            data = self.read_json_body()
            try:
                res = service.record_merchant_cash_settlement(
                    business_id=data.get("business_id", ""),
                    dispatcher_id=user["uid"],
                    order_ids=data.get("order_ids", []),
                    payout_method=data.get("payout_method", "cash_envelope"),
                    notes=data.get("notes")
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/auth/login":
            client_ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
            ok_rate, rate_err = security_monitor.check_rate_limit(client_ip, path, max_hits=15, window_sec=60)
            if not ok_rate:
                return self.send_json({"error": rate_err}, 429)
            data = self.read_json_body()
            email = data.get("email", "").strip().lower()
            password = data.get("password", "")
            with service.get_connection() as conn:
                user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                if not user or not verify_password(user["password_hash"], password):
                    return self.send_json({"error": "Invalid email or password"}, 401)
                token = generate_token(user["id"], user["email"], user["role"])
                return self.send_json({
                    "token": token,
                    "user": {
                        "id": user["id"],
                        "email": user["email"],
                        "full_name": user["full_name"],
                        "role": user["role"]
                    }
                })

        if path == "/api/auth/forgot-password":
            client_ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
            ok_rate, rate_err = security_monitor.check_rate_limit(client_ip, path, max_hits=5, window_sec=300)
            if not ok_rate:
                return self.send_json({"error": rate_err}, 429)
            data = self.read_json_body()
            try:
                res = service.request_password_reset(
                    email=data.get("email", ""),
                    channel=data.get("channel", "email"),
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/auth/reset-password":
            client_ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
            ok_rate, rate_err = security_monitor.check_rate_limit(client_ip, path, max_hits=10, window_sec=300)
            if not ok_rate:
                return self.send_json({"error": rate_err}, 429)
            data = self.read_json_body()
            try:
                res = service.confirm_password_reset(
                    token=data.get("token", ""),
                    new_password=data.get("new_password", ""),
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/admin/users/reset-link":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            data = self.read_json_body()
            try:
                res = service.admin_generate_reset_link(
                    admin_user_id=user["uid"],
                    target_email=data.get("email", ""),
                    channel=data.get("channel", "whatsapp"),
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # 2. Business Registration (Onboarding)
        if path == "/api/businesses/register":
            data = self.read_json_body()
            try:
                res = service.register_business(
                    owner_name=data.get("owner_name", ""),
                    owner_email=data.get("owner_email", ""),
                    password=data.get("password", "Pass2026!"),
                    trading_name=data.get("trading_name", ""),
                    category_id=data.get("category_id", ""),
                    primary_location_id=data.get("primary_location_id", ""),
                    description_en=data.get("description_en", ""),
                    description_es=data.get("description_es", ""),
                    phone=data.get("phone", ""),
                    whatsapp=data.get("whatsapp", ""),
                    website_url=data.get("website_url", ""),
                    address=data.get("address", ""),
                    serves_entire_area=bool(data.get("serves_entire_area")),
                    rnc_tax_id=data.get("rnc_tax_id"), # Optional
                    service_area_ids=data.get("service_area_ids", []),
                    initial_services=data.get("services", []),
                    legal_name=data.get("legal_name"),
                    referred_by_rep_code=data.get("referred_by_rep_code")
                )
                return self.send_json({
                    "success": True,
                    "message": "Application submitted successfully and is awaiting review.",
                    "data": res
                }, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/admin/sales-reps":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden"}, 403)
            data = self.read_json_body()
            try:
                res = service.create_sales_rep(
                    full_name=data.get("full_name", ""),
                    phone=data.get("phone", ""),
                    email=data.get("email", ""),
                    commission_share_rate=float(data.get("commission_share_rate", 0.25)),
                    rep_code=data.get("rep_code")
                )
                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # 3. Contact Form Submission
        if path == "/api/contact":
            data = self.read_json_body()
            try:
                res = service.submit_contact_form(
                    business_id=data.get("business_id", ""),
                    sender_name=data.get("name", ""),
                    sender_contact=data.get("contact", ""),
                    message=data.get("message", "")
                )
                return self.send_json({"success": True, "message": "Message sent to business.", "data": res})
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Phase 2: Place Guest Order
        if path == "/api/orders":
            data = self.read_json_body()
            cust_dict = data.get("customer") or {}
            if not isinstance(cust_dict, dict):
                cust_dict = {}
            if not cust_dict.get("name") and data.get("customer_name"):
                cust_dict["name"] = data.get("customer_name")
            if not cust_dict.get("phone") and data.get("customer_phone"):
                cust_dict["phone"] = data.get("customer_phone")
            if not cust_dict.get("email") and data.get("customer_email"):
                cust_dict["email"] = data.get("customer_email")

            notes_val = data.get("customer_notes") or data.get("notes") or ""
            proof_url = data.get("payment_proof_url")
            proof_hash = None
            proof_disk_path = None
            proof_b64 = data.get("payment_proof_image")

            if proof_b64 and isinstance(proof_b64, str) and len(proof_b64) > 20:
                import base64
                import hashlib
                import uuid
                try:
                    b64_payload = proof_b64.split(",", 1)[1] if "," in proof_b64 else proof_b64
                    raw_bytes = base64.b64decode(b64_payload, validate=True)
                except Exception:
                    return self.send_json({"error": "Invalid payment proof image encoding."}, 400)

                if len(raw_bytes) > 5 * 1024 * 1024:
                    return self.send_json({"error": "Payment proof image exceeds 5 MB limit."}, 400)

                is_jpeg = raw_bytes.startswith(b"\xff\xd8\xff")
                is_png = raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
                is_webp = raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP"
                if not (is_jpeg or is_png or is_webp):
                    return self.send_json({"error": "Only JPG, PNG, or WEBP payment screenshots are allowed."}, 400)

                proof_hash = hashlib.sha256(raw_bytes).hexdigest()
                with service.get_connection() as conn:
                    dup = conn.execute(
                        "SELECT order_number FROM orders WHERE payment_proof_hash = ? LIMIT 1",
                        (proof_hash,)
                    ).fetchone()
                if dup:
                    return self.send_json({
                        "error": f"Duplicate payment screenshot detected (already used on {dup['order_number']}). Please upload a new confirmation screenshot."
                    }, 400)

                ext = ".png" if is_png else (".webp" if is_webp else ".jpg")
                proof_dir = os.path.join(FRONTEND_DIR, "uploads", "proofs")
                os.makedirs(proof_dir, exist_ok=True)
                fname = f"proof_{uuid.uuid4().hex[:12]}{ext}"
                proof_disk_path = os.path.join(proof_dir, fname)
                with open(proof_disk_path, "wb") as pf:
                    pf.write(raw_bytes)
                proof_url = f"/frontend/uploads/proofs/{fname}"

            try:
                res = service.place_order(
                    business_id=data.get("business_id", ""),
                    customer_data=cust_dict,
                    items=data.get("items", []),
                    fulfillment_type=data.get("fulfillment_type", "pickup"),
                    delivery_address=data.get("delivery_address", ""),
                    order_origin=data.get("order_origin", "mavunqo"),
                    customer_notes=notes_val,
                    payment_method=data.get("payment_method", "cash"),
                    driver_tip=float(data.get("driver_tip", 0.0) or 0.0),
                    payment_proof_url=proof_url,
                    payment_proof_hash=proof_hash,
                    delivery_pin_lat=float(data["delivery_pin_lat"]) if data.get("delivery_pin_lat") is not None else None,
                    delivery_pin_lng=float(data["delivery_pin_lng"]) if data.get("delivery_pin_lng") is not None else None,
                    promo_opt_in=bool(data.get("promo_opt_in", True)),
                    promo_longterm_opt_in=bool(data.get("promo_longterm_opt_in", False)),
                    idempotency_key=data.get("idempotency_key")
                )

                # Send non-blocking email alert for Zelle / Bank Transfer / Wise orders
                if not res.get("duplicate_prevented") and res.get("payment_method") in ("zelle", "transfer", "wise"):
                    import threading
                    from .payment_monitor import send_payment_alert_email
                    alert_payload = {
                        "order_number": res.get("order_number"),
                        "payment_method": res.get("payment_method"),
                        "total": res.get("total"),
                        "business_name": res.get("business_name"),
                        "customer_name": cust_dict.get("name", ""),
                        "customer_phone": cust_dict.get("phone", ""),
                    }
                    threading.Thread(
                        target=send_payment_alert_email,
                        args=(alert_payload, proof_disk_path),
                        daemon=True
                    ).start()

                # Send non-blocking locked-phone alert to merchant for all new orders
                if not res.get("duplicate_prevented"):
                    try:
                        import threading
                        from .payment_monitor import send_merchant_new_order_alert
                        with service.get_connection() as conn:
                            brow = conn.execute(
                                "SELECT COALESCE(NULLIF(alert_email, ''), NULLIF(public_email, '')) AS alert_dest FROM businesses WHERE id = ?",
                                (res.get("business_id", ""),)
                            ).fetchone()
                        threading.Thread(
                            target=send_merchant_new_order_alert,
                            args=({
                                "kind": "ORDER",
                                "ref_number": res.get("order_number"),
                                "business_id": res.get("business_id", ""),
                                "business_name": res.get("business_name"),
                                "merchant_email": brow["alert_dest"] if brow else None,
                                "summary": f"{res.get('payment_method', 'cash').upper()} - RD$ {res.get('total', 0):.2f} ({data.get('fulfillment_type', 'pickup')})",
                            }, DB_PATH),
                            daemon=True
                        ).start()
                    except Exception:
                        pass

                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/orders/promo-preference":
            data = self.read_json_body()
            try:
                res = service.update_promo_preference_by_token(
                    status_token=data.get("token", ""),
                    promo_opt_in=bool(data.get("promo_opt_in", False)),
                    promo_longterm_opt_in=bool(data.get("promo_longterm_opt_in", False))
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/promo/location-checkin":
            data = self.read_json_body()
            try:
                res = service.update_promo_location_checkin(
                    phone=data.get("phone"),
                    status_token=data.get("token"),
                    location_id=data.get("location_id"),
                    in_service_area=bool(data.get("in_service_area", True))
                )
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Phase 2: Merchant Update Order Status
        if path.startswith("/api/owner/businesses/") and path.endswith("/catalog"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            data = self.read_json_body()
            try:
                res = service.add_merchant_catalog_item(user["uid"], biz_id, data)
                return self.send_json(res, 201)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/owner/businesses/") and "/orders/" in path and path.endswith("/status"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            order_id = parts[6]
            data = self.read_json_body()
            try:
                res = service.update_order_status(
                    user_id=user["uid"],
                    business_id=biz_id,
                    order_id=order_id,
                    new_status=data.get("status", ""),
                    estimated_minutes=int(data.get("estimated_minutes", 0)),
                    reason=data.get("reason", ""),
                    cash_received=data.get("cash_received")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Multi-Vertical: Book Hospitality Lodging Unit (City Lights)
        if path == "/api/hospitality/book":
            data = self.read_json_body()
            try:
                res = service.book_lodging_unit(
                    business_id=data.get("business_id", ""),
                    unit_id=data.get("unit_id", ""),
                    guest_data=data.get("guest", {}),
                    check_in=data.get("check_in", ""),
                    check_out=data.get("check_out", ""),
                    guest_count=int(data.get("guest_count", 1))
                )
                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Multi-Vertical: Staff Check-in & Cash Collection
        if path.startswith("/api/owner/businesses/") and "/reservations/" in path and path.endswith("/checkin"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            res_id = parts[6]
            data = self.read_json_body()
            try:
                res = service.process_staff_checkin(
                    user_id=user["uid"],
                    business_id=biz_id,
                    reservation_id=res_id,
                    cash_collected=float(data.get("cash_collected", 0.0)),
                    staff_notes=data.get("notes", "")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/owner/businesses/") and path.endswith("/plan"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            data = self.read_json_body()
            try:
                res = service.subscribe_owner_business(
                    user_id=user["uid"],
                    business_id=biz_id,
                    plan_code=data.get("plan_code", ""),
                    billing_currency=data.get("billing_currency", "DOP")
                )
                return self.send_json(res, 201)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Order In-App Masked Chat Post (POST)
        if path == "/api/orders/messages":
            data = self.read_json_body()
            token = data.get("token", "")
            order_id = data.get("order_id", "")
            msg = data.get("message", "")
            sender_role = data.get("sender_role", "customer")
            sender_name = data.get("sender_name", "")
            try:
                res = service.post_order_message(
                    message=msg,
                    sender_role=sender_role,
                    sender_name=sender_name,
                    order_id=order_id,
                    status_token=token
                )
                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # WhatsApp Inbound Webhook (POST)
        if path == "/api/whatsapp/webhook":
            content_length = int(self.headers.get("Content-Length", 0))
            payload_bytes = self.rfile.read(content_length)
            raw_payload = payload_bytes.decode("utf-8")
            sig_header = self.headers.get("X-Hub-Signature-256", "")
            app_secret = os.environ.get("MAVUNQO_WA_APP_SECRET", "").strip()

            # Keep the live webhook disabled until Meta credentials are configured.
            if not app_secret:
                return self.send_json({"error": "WhatsApp webhook is not configured"}, 503)
            if not verify_webhook_signature(payload_bytes, sig_header, app_secret):
                return self.send_json({"error": "Invalid signature"}, 401)
                
            try:
                event_data = json.loads(raw_payload)
            except Exception:
                return self.send_json({"error": "Malformed JSON"}, 400)
                
            import uuid
            event_id = event_data.get("id", "evt_" + uuid.uuid4().hex[:12])
            entry = event_data.get("entry", [{}])[0]
            changes = entry.get("changes", [{}])[0]
            val = changes.get("value", {})
            messages = val.get("messages", [])
            
            if not messages:
                return self.send_json({"status": "acknowledged"})
                
            msg = messages[0]
            msg_id = msg.get("id", "msg_" + uuid.uuid4().hex[:12])
            from_phone = msg.get("from", "")
            text_body = msg.get("text", {}).get("body", "")
            
            # Idempotency guard
            if not record_and_check_idempotency(DB_PATH, event_id, msg_id, "message", raw_payload):
                return self.send_json({"status": "duplicate_ignored"}, 200)
                
            # Check opt keywords (STOP / START)
            opt_resp = process_inbound_opt_keywords(DB_PATH, from_phone, text_body)
            if opt_resp:
                delivery = wa_cloud.send_text(from_phone, opt_resp)
                return self.send_json({"status": "opt_handled", "delivery": delivery.get("status")})

            # Merchant onboarding takes precedence only after an explicit onboarding
            # command or while the sender has an active onboarding session.
            if wa_onboarding.should_handle(from_phone, text_body):
                onboarding_result = wa_onboarding.handle_message(from_phone, text_body)
                delivery = wa_cloud.send_text(from_phone, onboarding_result.get("response", ""))
                return self.send_json({
                    "status": "onboarding_processed",
                    "onboarding_status": onboarding_result.get("status"),
                    "delivery": delivery.get("status"),
                })

            bot_result = wa_bot.handle_message(from_phone, text_body)
            reply = bot_result.get("text") or bot_result.get("response", "")
            delivery = wa_cloud.send_text(from_phone, reply)
            return self.send_json({"status": "processed", "delivery": delivery.get("status")})
                
        # Simulator & Testing: Direct WhatsApp Bot Message (POST)
        if path == "/api/whatsapp/test-message":
            data = self.read_json_body()
            from_phone = data.get("from", "+18095551234")
            text_body = data.get("message", "").strip()
            if not text_body:
                return self.send_json({"error": "Message is required"}, 400)
            
            bot_result = wa_bot.handle_message(from_phone, text_body)
            return self.send_json({"status": "processed", "bot": bot_result, "reply": bot_result.get("response", "")})

        # Confirm Secure Single-Use Order (POST)
        if path == "/api/orders/secure-checkout/confirm":
            data = self.read_json_body()
            token = data.get("token", "")
            with service.get_connection() as conn:
                tok = conn.execute(
                    "SELECT * FROM secure_order_tokens WHERE token = ? AND status = 'active'",
                    (token,)
                ).fetchone()
                if not tok:
                    return self.send_json({"error": "Single-use token already consumed, revoked or invalid."}, 400)
                if tok["expires_at"] < int(time.time()):
                    conn.execute("UPDATE secure_order_tokens SET status = 'expired' WHERE token = ?", (token,))
                    conn.commit()
                    return self.send_json({"error": "Token has expired."}, 410)
                
                # Consume token immediately
                conn.execute("UPDATE secure_order_tokens SET status = 'consumed' WHERE token = ?", (token,))
                conn.commit()
                
            try:
                res = wa_service.create_whatsapp_assisted_order(
                    business_id=data.get("business_id", ""),
                    customer_phone=data.get("customer_phone", "8095551234"),
                    items=data.get("items", []),
                    fulfillment_type=data.get("fulfillment_type", "delivery"),
                    delivery_address=data.get("delivery_address", ""),
                    customer_notes=data.get("notes", ""),
                    attribution_payload=data.get("attribution")
                )
                return self.send_json(res, 201)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Merchant Ops: Update Status (POST)
        if path.startswith("/api/merchant/orders/") and path.endswith("/status"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            order_id = parts[4]
            data = self.read_json_body()
            try:
                res = wa_service.update_order_status_by_staff(
                    user_id=user["uid"],
                    business_id=data.get("business_id", ""),
                    order_id=order_id,
                    new_status=data.get("status", ""),
                    notes=data.get("notes", "")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Merchant Ops: Record Cash Collection (POST)
        if path.startswith("/api/merchant/orders/") and path.endswith("/cash-record"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            order_id = parts[4]
            data = self.read_json_body()
            try:
                res = wa_service.record_cash_collection(
                    user_id=user["uid"],
                    business_id=data.get("business_id", ""),
                    order_id=order_id,
                    amount_collected=float(data.get("amount_collected", 0.0)),
                    is_exception=bool(data.get("is_exception", False)),
                    exception_notes=data.get("notes", "")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Merchant Ops: Propose Substitution (POST)
        if path.startswith("/api/merchant/orders/") and path.endswith("/substitutions"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            order_id = parts[4]
            data = self.read_json_body()
            try:
                res = wa_service.propose_item_substitution(
                    user_id=user["uid"],
                    business_id=data.get("business_id", ""),
                    order_id=order_id,
                    original_item_id=data.get("original_item_id", ""),
                    proposed_item_id=data.get("proposed_item_id", "")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Merchant Ops: Controlled Manual WhatsApp Fallback (POST)
        if path.startswith("/api/merchant/orders/") and path.endswith("/fallback-handoff"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            order_id = parts[4]
            data = self.read_json_body()
            try:
                res = wa_service.initiate_manual_whatsapp_fallback(
                    user_id=user["uid"],
                    business_id=data.get("business_id", ""),
                    order_id=order_id,
                    reason=data.get("reason", "")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # Break-Glass Exceptional Customer Access (POST)
        if path.startswith("/api/admin/orders/") and path.endswith("/exceptional-access"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            order_id = parts[4]
            data = self.read_json_body()
            try:
                res = wa_service.break_glass_exceptional_access(
                    user_id=user["uid"],
                    business_id=data.get("business_id", ""),
                    order_id=order_id,
                    reason=data.get("reason", "")
                )
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        # 4. Admin Approvals
        if path.startswith("/api/admin/applications/") and path.endswith("/approve"):
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            parts = path.split("/")
            biz_id = parts[4]
            try:
                service.approve_business(user["uid"], biz_id)
                return self.send_json({"success": True, "message": "Business approved and published!"})
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/admin/applications/") and path.endswith("/reject"):
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            parts = path.split("/")
            biz_id = parts[4]
            data = self.read_json_body()
            try:
                service.reject_business(user["uid"], biz_id, reason=data.get("reason", "Did not meet requirements"))
                return self.send_json({"success": True, "message": "Business application rejected."})
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path == "/api/admin/settings":
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            data = self.read_json_body()
            try:
                res = service.update_platform_settings(user["uid"], data)
                return self.send_json({"success": True, "settings": res})
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/admin/businesses/") and path.endswith("/commission"):
            user = self.get_auth_user()
            if not user or user.get("role") != "admin":
                return self.send_json({"error": "Forbidden: Admin access only"}, 403)
            parts = path.split("/")
            biz_id = parts[4]
            data = self.read_json_body()
            try:
                res = service.set_business_commission_rate(user["uid"], biz_id, data.get("custom_commission_rate"))
                return self.send_json(res)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        return self.send_error(404, "Not Found")

    def do_PUT(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/owner/businesses/") and "/catalog/" in path:
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            item_id = parts[6]
            data = self.read_json_body()
            try:
                res = service.update_merchant_catalog_item(user["uid"], biz_id, item_id, data)
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        if path.startswith("/api/owner/businesses/"):
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            biz_id = path.replace("/api/owner/businesses/", "").strip("/")
            data = self.read_json_body()
            try:
                res = service.update_business_profile(user["uid"], biz_id, data)
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        return self.send_error(404, "Not Found")

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/owner/businesses/") and "/catalog/" in path:
            user = self.get_auth_user()
            if not user:
                return self.send_json({"error": "Unauthorized"}, 401)
            parts = path.split("/")
            biz_id = parts[4]
            item_id = parts[6]
            try:
                res = service.delete_merchant_catalog_item(user["uid"], biz_id, item_id)
                return self.send_json(res)
            except PermissionError as e:
                return self.send_json({"error": str(e)}, 403)
            except Exception as e:
                return self.send_json({"error": str(e)}, 400)

        return self.send_error(404, "Not Found")

def run_server(port=8080, db_path=None):
    if db_path:
        global service
        service = MavunqoService(db_path)
    server_address = ('0.0.0.0', port)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    httpd = socketserver.TCPServer if False else socketserver.ThreadingTCPServer(server_address, MavunqoRequestHandler)
    try:
        import threading
        from .payment_monitor import process_pending_notifications
        threading.Thread(target=process_pending_notifications, args=(DB_PATH,), daemon=True).start()
    except Exception:
        pass
    print(f"Mavunqo server active on http://127.0.0.1:{port} and http://localhost:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

if __name__ == "__main__":
    from .seed import seed_database
    seed_database(DB_PATH)
    port = int(os.environ.get("PORT", 8080))
    run_server(port)
