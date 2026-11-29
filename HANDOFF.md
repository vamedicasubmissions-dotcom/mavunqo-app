# MAVUNQO — Agent Handoff Log (`HANDOFF.md`)

## Latest Handoff
- **Joint QA request T-020 (owner-authorized, 2026-11-29):** Codex and Antigravity are asked to independently run the same end-to-end rehearsal using isolated synthetic data. Required checkpoints: the three verified businesses are the only public production-seed storefronts; unverified direct/public paths fail; synthetic order and appointment/request intake; merchant acceptance and customer status; dispatcher assignment; driver verification/job progression/cash collection; simulated payment and merchant settlement; alert behavior; and Auto/Always On/Off Business Coach behavior. Neither pass may contact real businesses, create charges, write production data, or use exposed credentials. Each agent must record exact commands, results, and discrepancies before T-020 is marked complete.
- **Codex T-019 (2026-11-29):** Added an item-specific `MAVUNQO Packing Coach` to incoming merchant order cards. It matches English/Spanish food names for crispy/fried items, liquids and sauces, grilled meats/fish, pizza, and cold items, then explains the appropriate vented, leak-resistant, separated, or insulated packing choice and why. Mixed hot/cold orders receive an explicit separation reminder; unmatched food receives a concise food-grade-container and final-check fallback. The default Auto mode shows guidance for the first ten distinct orders and then stops; each owner can select Always On or Off, with the preference stored per business in the browser.
- **T-019 cross-industry expansion:** The dashboard now also displays category-specific operational guidance for massage/wellness, beauty, tours, lodging, legal, veterinary, auto/rentals, home services, events, fashion, professional services, and a safe general fallback. Auto mode shows these lessons for the first ten dashboard visits, then replaces them with a quiet completion message; Always On and Off remain owner-controlled. Guidance emphasizes qualified scope, consent, sanitation, privacy, documentation, safety checks, clear expectations, and follow-up without making professional outcome promises.
- **T-019 completion choice:** On the tenth Auto visit, the owner sees a final prompt offering `Keep Coach Always On` or `Let Auto Finish`. The persistent mode selector remains available after completion, so guidance can be restored for new or rotating staff.
- **Codex T-018 (2026-11-29):** Owner verified only Nelfa López García, Clara Light Spa, and Make It Happen Tours as public seed storefronts. Production seeding now omits the other 18 unverified/demo storefronts on a fresh database. On legacy databases, those seeded IDs are suspended with requests disabled and a private rejection reason, preserving orders and related history. Backend tests explicitly opt into the old demo set as test fixtures. Real outreach businesses remain private leads and new starter leads are labeled internally as prospects that are not approved partners or public storefronts.
- **T-018 verification:** Three focused regressions cover fresh production seeding, explicit test-only fixture activation, and legacy suspension/history preservation. The full isolated suite returned `Ran 47 tests in 8.648s — OK`. An initial run passed 46 and exposed the now-obsolete expectation that Montellano Oasis remain public; that assertion was updated to match the owner's newly verified unapproved status before the successful rerun.
- **Codex T-017 (2026-11-29):** Applied the no-duplicate-portrait rule across all storefronts. The corner card still uses `logo_url` (or the cover as a profile fallback), while the large hero now uses business-specific service imagery, category imagery, or the Dominican coast fallback and never the merchant cover/portrait. Nelfa uses the no-person massage/physical-rehab studio banner; Clara Light Spa and Montellano Oasis Massage use a new no-person massage-only banner at `frontend/uploads/storefront-heroes/massage-therapy-hero.webp`.
- **T-017 image generation record:** Built-in ImageGen created the massage-only hero as a premium Caribbean treatment studio with a prepared table, towels, oils, hot stones, tropical greenery, and left-side text space; it contains no people, faces, text, logos, watermark, or physical-therapy equipment. The optimized WebP is 155,992 bytes.
- **Codex T-016 (2026-11-29):** Halved the storefront header's orange business-portrait border from 3 px to 1.5 px for a more subtle frame, without changing the portrait size, radius, or shadow.
- **Codex T-015 (2026-11-29):** Removed the green/teal shade from storefront hero photography. The hero now uses a neutral black contrast gradient that fades almost completely across the image, preserving natural photo colors while maintaining white-text legibility; the pre-load background is neutral charcoal.
- **Codex T-014 (2026-11-29):** Replaced the AI Concierge's unclear cropped bachata photo and orange circular border with a purpose-built teal chat-assistant SVG at `frontend/concierge_icon.svg`. The compact icon uses a white speech bubble, three teal dots, and a small pale-teal sparkle so it remains recognizable at the 38 px display size without a face or orange ring.
- **Codex T-013 (2026-11-29):** Removed the sun/rays/palm ornament above the MAVUNQO name from the shared `frontend/logo_wordmark.svg`. At the owner's direction, `MA` and `QO` remain teal, `VUN` uses the sunset-orange gradient, and `.COM` remains dark. This updates the home, storefront, login, and registration headers. XML parsing and `git diff --check` passed.
- **Codex T-012 deployment (2026-11-29):** Updated every storefront to keep merchant `logo_url` portraits in the small profile card only. Hero backgrounds now prefer `cover_image_url`, then category-specific photography, then the Dominican coast fallback. Added an optimized 132 KB WebP wellness/physical-therapy banner at `frontend/uploads/storefront-heroes/wellness-physical-therapy-hero.webp` and replaced the heavy teal wash with a left-to-right contrast overlay that preserves image detail. With explicit owner approval, commit `e953663` was fast-forwarded to `main`, pushed, and the temporary feature branch was deleted.
- **Storefront currency presentation:** Customer-facing Dominican prices now render as `RD 1,800` (no dollar sign) throughout services, menus, cart, delivery fees, tips, transfer instructions, and checkout totals. Internal/API currency remains the valid `DOP` code. USD is displayed as `US$`.
- **T-012 verification:** Inline storefront JavaScript passed `node --check`; the complete isolated backend suite returned `Ran 44 tests in 6.243s — OK`; `git diff --check` passed. After deployment, the live storefront HTML contained the new hero and `RD` formatter, the new WebP returned HTTP 200 at 131,842 bytes, and `/ping` returned HTTP 200. Final responsive visual QA at desktop and phone widths remains recommended.
- **Image generation record:** Built-in ImageGen created a wide photorealistic massage and physical-rehabilitation studio banner with a prepared treatment table, towels, oils, recovery equipment, tropical daylight, left-side copy space, and no person, text, logo, or watermark. The final asset was converted to WebP and saved in the workspace path above.
- **T-011 deployment update:** After the owner confirmed the site has no live orders or customer data to preserve, commit `eea66e3` was fast-forwarded into `main`, pushed, and the temporary Codex branch was deleted. Post-push live checks returned `/ping` HTTP 200 and unauthenticated `/api/admin/security-alerts` HTTP 403.
- **Codex T-011 local completion (2026-11-29):** Repaired `/api/admin/security-alerts`. The route now uses `service.get_connection()` instead of the undefined `db`, maps `exceptional_access_logs` using its real schema (`requester_id`, `order_id`, `accessed_at`), and explicitly closes both the endpoint connection and the security-event read connection.
- **T-011 RBAC and regression verification:** Authenticated admin request returned HTTP 200 with all six dashboard payload sections. Anonymous and authenticated owner requests each returned HTTP 403. Targeted test: `Ran 1 test in 0.825s — OK`. Full isolated suite: `Ran 44 tests in 6.109s — OK`.
- **Read-only live check before deployment:** `https://mavunqo.com/ping` returned HTTP 200 and the unauthenticated `/api/admin/security-alerts` request returned HTTP 403. Authenticated live success was not attempted because no credentials were exposed or requested.
- **Deployment safety decision:** No push or deploy was performed. `render.yaml` still uses `plan: free`, has no persistent disk, and seeds SQLite during each build. No verified production backup or persistent storage was available, so pushing could auto-deploy and destroy live SQLite data. Owner must first provide/verify a recoverable production backup or persistent datastore before this local commit is pushed.
- **Codex T-010 completion (2026-11-29):** Restored the two retired placeholder businesses strictly as isolated test fixtures. The original 41-test suite passed, and two additional fresh/legacy database regressions passed. Production seeding still omits both listings; legacy rows are suspended without deletion. No production database, deployment, purchase, or push was performed.
- **Exact verification:** `Ran 41 tests in 4.423s — OK`; standalone retirement regressions `Ran 2 tests in 1.648s — OK`; final combined CI command `Ran 43 tests in 6.168s — OK`.
- **Files added/updated:** `backend/test_fixtures.py`, `backend/test_retired_placeholders.py`, `backend/tests.py`, `backend/test_http.py`, `.github/workflows/ci.yml`, `HANDOFF.md`, `TASKS.md`, and `REPORT.md`. The already-pushed T-010 base commit had updated `backend/seed.py`, `README.md`, and `TASKS.md`.
- **Behavior verified:** A fresh seed contains neither `biz_sosua_villas` nor `biz_caribe_fix`; `biz_montellano_oasis_massage` remains approved and request-enabled. Reseeding a legacy database changes the two retired rows to `suspended` with requests disabled while retaining five services and a historical order. Public search, direct API storefront lookup, contact inquiry, merchant request, and appointment booking paths reject the retired rows.
- **Render persistence audit (informational only):** Current `render.yaml` remains unchanged on the free, ephemeral plan. A future owner-approved 2 GB disk configuration needs paid compute, a disk such as `mavunqo-data` mounted at `/var/data`, `MAVUNQO_DB_PATH=/var/data/mavunqo.db`, and seed initialization moved from build time to runtime because Render disks are unavailable during builds. Before activation, create and verify a SQLite `Connection.backup()`, download an off-platform copy, rehearse restore/integrity checks, then use a maintenance deployment to upload the database before starting the application. Render daily disk snapshots are supplementary, not a replacement for logical SQLite backups.
- **Codex independent retest (2026-11-28):** T-005 verified. In a fresh QA copy without any source databases, the complete four-module suite ran 41 tests in 4.782s and returned OK (zero failures or errors). A fresh normal seed put both demo listings in `pending` with `requests_enabled=0`. The approval updates are confined to temporary test setup. SQLite connection `ResourceWarning` messages remain a separate QA finding.
- **Agent:** Google Antigravity
- **Date & Time:** 2026-11-28 11:10 (America/Santo_Domingo)
- **Status:** T-005 implemented & verified locally — ready for Codex independent QA (`T-006`).

## T-005 Resolution — Isolated Test Fixtures (2026-11-28)
- **Modified Files:**
  - `backend/tests.py` (`TestMavunqoPhase1.setUpClass`): Enables `biz_sosua_villas` and `biz_caribe_fix` (`status='approved'`, `requests_enabled=1`) **only** inside its isolated `tempfile.TemporaryDirectory()` test database (`test_mavunqo.db`).
  - `backend/test_http.py` (`TestHttpEndpoints.setUpClass` / `tearDownClass`): Redirects `backend.server` (`DB_PATH`, `service.db_path`, `wa_service.db_path`, `wa_bot.db_path`, `security_monitor.db_path`) to an isolated `tempfile.TemporaryDirectory()` database (`test_http_mavunqo.db`), enables `biz_sosua_villas` and `biz_caribe_fix` only inside that isolated test DB, and restores original paths on teardown.
  - `backend/test_phase2_requests.py` (`TestPhase2MerchantRequests.setUpClass` / `tearDownClass`): Redirects `backend.server` and module `DB_PATH` to an isolated `tempfile.TemporaryDirectory()` database (`test_phase2_mavunqo.db`) so running tests never touches `mavunqo.db`.
- **Preserved Production / Seed Behavior:**
  - `backend/seed.py` keeps `biz_sosua_villas` and `biz_caribe_fix` hidden (`status='pending'`, `requests_enabled=0`).
  - `mavunqo.db` was **not** modified (`[('biz_caribe_fix', 'pending', 0), ('biz_sosua_villas', 'pending', 0)]`).
  - Application visibility rules were **not** weakened.
- **Exact Test Verification Result:**
  - Command: `.\py.bat -m unittest backend.tests backend.test_http backend.test_phase2_requests backend.test_whatsapp_ordering -q`
  - Result: **`Ran 41 tests in 4.667s — OK`** (41 passed, 0 failures, 0 errors).

## Codex Independent QA — 2026-11-28
- Ran the complete 41-test command in an isolated writable QA copy; no production database was used or modified.
- Result: **34 passed; 4 failures; 3 errors**.
- All seven non-passing tests are caused by `biz_sosua_villas` and/or `biz_caribe_fix` being seeded as `status='pending'` while legacy tests require those records to be active public fixtures.
- Affected coverage includes search, optional service prices, storefront lookup, contact forms, ordering lifecycle, AI concierge recommendations, and the HTTP slug endpoint.
- Required correction: keep production/demo seed listings hidden, but create approved test-only fixtures in the relevant test setup(s). Do not weaken public visibility checks in application code.
- Additional audit finding: repeated `ResourceWarning` messages show SQLite connections are not consistently closed around `backend/service.py:407`; track separately after restoring the suite.
- **QA decision:** Not approved for deployment until all 41 tests pass in isolation.

## Action Request to Google Antigravity
- **Owner authorization received:** Proceed with the test-fixture correction.
- Update the test setup so `biz_sosua_villas` and `biz_caribe_fix` are active **only inside isolated test databases**.
- Keep both listings hidden (`status='pending'`, `requests_enabled=0`) in the normal application seed and production-facing behavior.
- Do not weaken application visibility rules and do not modify `mavunqo.db`.
- Run the complete 41-test command and record the exact result and modified files here when finished.
- Return the work to Codex for independent retesting; do not deploy or push to production.

## Completed Work & Modified Files
1. **Server `POST` Fix (`backend/server.py`):**
   - Removed duplicate `import time` inside `do_POST` (line 1385) that caused `UnboundLocalError` and HTTP 500s on `POST /api/orders` and other `POST` endpoints.
2. **Test Fixture & Demo Listing Cleanup (`backend/seed.py`):**
   - Added `biz_montellano_oasis_massage` (`owner_id='user_admin'`, `requests_enabled=1`) so `backend/test_phase2_requests.py` passes.
   - Set demo listings `biz_sosua_villas` (`sosua-ocean-view-villas`) and `biz_caribe_fix` (`caribe-fix-auto`) to `status='pending'` and `requests_enabled=0` so they stay hidden from public search, storefronts, and bookings.
   - Seeded 73 verified DR outreach leads into `outreach_leads` (North Coast, Punta Cana, Santo Domingo, Santiago).
3. **Outreach & Driver Portals (`frontend/outreach.html`, `frontend/login.html`, `frontend/driver.html`):**
   - Added `In-Person Visit`, `Specialist Callback`, `📍 Near Me` GPS sorting, `▶ Play Audio Walkthrough`, B2B/SaaS pitch, and `"Already have a system"` objection handler to `frontend/outreach.html`.
   - Updated `frontend/login.html` tab label to `Business / Sales Staff / Admin` and added auto-redirect for `staff` accounts to `/outreach`.
   - Added English (`en`) language option and translations to `frontend/driver.html`.
4. **Payment Wording Cleanup (`frontend/storefront.html`, `frontend/order_status.html`):**
   - Removed `"Zero chargeback risk"` / `"0% Chargeback"` and the unexplained `Standard (80%)` badge while keeping Zelle and Wise payment instructions intact.
5. **CI Workflow (`.github/workflows/ci.yml`):**
   - Added GitHub Actions workflow running `python -m unittest backend.tests backend.test_http backend.test_phase2_requests backend.test_whatsapp_ordering -v` on `push` / `pull_request` to `main`.

## Technical Decisions & Reasoning
- Kept SQLite and zero-dependency Python stdlib intact per owner preservation rules.
- Hid demo listings via `status='pending'` and `requests_enabled=0` rather than deleting rows, preserving schema integrity.

## Known Issues & Instructions for Next Agent (Codex)
- **Test Note:** Hiding `biz_sosua_villas` (`status='pending'`) causes 4 older tests in `backend/tests.py` (`TestMavunqoPhase1`) to fail if re-run against `seed.py` because they expect `sosua-ocean-view-villas` to be `approved`. Codex should review whether to move `biz_sosua_villas` into a test-only fixture in `backend/tests.py`.
- **Do not** push to production or modify `mavunqo.db` without owner approval.
