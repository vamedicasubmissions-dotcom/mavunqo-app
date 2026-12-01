# MAVUNQO — Project Owner Report (`REPORT.md`)

## 1. Overall Project Status
- **T-025 AI Concierge viewport repair:** The locally verified drawer now fits short, zoomed, and mobile screens, scrolls its conversation internally, keeps the close control visible, and also closes with Escape. JavaScript syntax, whitespace checks, and all 48 isolated backend tests pass. It has not yet been pushed or deployed.
- **T-021 insurance partnership leads:** Three regulator-listed insurers—Seguros Reservas, Seguros Universal, and Humano Seguros—are now private, rep-assigned outreach prospects. They are not public listings. The sales guide transparently offers a six-month free referral pilot, explains the later optional advertising invitation, and requires provider-controlled insurance activity plus privacy-safe referral measurement.
- **T-019 adaptive business coaching:** Every industry receives category-specific operational guidance on the merchant dashboard, including massage/wellness, tours, lodging, legal, veterinary, auto, home services, events, retail, and food. On the tenth Auto visit, owners are asked whether to keep the coach always on before it eases back; Auto/Always On/Off remains available. Food orders additionally receive item-specific packing guidance.
- **T-018 verified storefront cleanup:** Production seed storefronts are limited to the three owner-verified businesses: Nelfa López García, Clara Light Spa, and Make It Happen Tours. Eighteen unverified/demo storefronts are omitted from fresh production databases and safely suspended on legacy reseeds; private real-business outreach leads remain available and are labeled as unapproved prospects. All 47 isolated tests pass.
- **T-017 storefront service imagery:** Every storefront now separates the merchant portrait from the large hero. Heroes depict the service/category instead; Nelfa has massage-and-rehabilitation equipment, while the massage-only listings use a dedicated spa-treatment scene.
- **T-016 storefront portrait frame:** Reduced the orange portrait outline by half, from 3 px to 1.5 px, for a subtler header treatment.
- **T-015 storefront header color:** Removed the green tint from storefront hero photos and retained only a neutral, fading contrast layer for readable text.
- **T-014 AI Concierge icon:** Replaced the ambiguous photo avatar and orange ring with a clear teal chat-assistant icon designed for the small header size.
- **T-013 wordmark cleanup:** Removed the sun decoration above the shared MAVUNQO wordmark; `MA` and `QO` are teal, `VUN` is orange, and `.COM` remains dark. The SVG validates successfully and affects the home, storefront, login, and registration headers.
- **Application:** Core directory, storefronts, WhatsApp ordering, `/outreach` portal, `/driver`, `/dispatcher`, and `/admin` are operational locally.
- **T-010 placeholder retirement:** The owner reports pushing the initial retirement commit (`d3de19e`). Codex completed the follow-up test-only fixtures and regression coverage locally; these follow-up edits have not been pushed or deployed by Codex.
- **T-011 Admin Security & Listing Health:** Endpoint repair was merged to main and pushed after the owner confirmed the pre-launch site has no live orders or customer data. Post-push `/ping` returned HTTP 200 and unauthenticated `/api/admin/security-alerts` returned HTTP 403.
- **T-012 storefront polish:** Deployed to `main` with owner approval. Storefronts separate portraits from hero imagery, include a dedicated wellness/physical-therapy banner, reduce the hero color wash, and display Dominican prices as `RD` while preserving `DOP` internally. All 44 tests pass; live HTML, image asset, and health checks returned HTTP 200. Final responsive visual QA remains recommended.

## 2. Completed & Verified Features
- **Backend API & Ordering:** `POST /api/orders` HTTP 500 fixed. On 2026-11-29, the original 41 tests passed in 4.423s; the final 43-test suite (including two retirement regressions) passed in 6.168s.
- **Retired placeholders:** Fresh production seeds omit Sosúa Ocean View Villa Rentals and Caribe Fix Auto & AC. Existing rows are suspended with requests disabled, preserving services and historical transactions. Test-only equivalents live outside production seeding. Montellano Oasis Massage was not changed.
- **Admin security alerts:** Fixed the undefined database reference, corrected the exceptional-access query to match the actual schema, and closed read connections explicitly. Admin HTTP 200 and unauthorized HTTP 403 behavior are covered by isolated tests; the complete 44-test suite passes.
- **Storefront visual system:** Business portraits are no longer duplicated as large hero backgrounds. Each storefront uses its own cover when available, otherwise category photography. A generated massage/rehabilitation banner is optimized to WebP. Visible Dominican prices use the requested `RD` prefix without a dollar sign.
- **Sales Outreach (`/outreach`):** 73 verified DR leads seeded, `📍 Near Me` GPS sorting, `▶ Play Audio Walkthrough`, `🤝 In-Person Visit`, `📞 Specialist Callback`, B2B/SaaS pitch, and staff auto-redirect on `/login`.
- **Driver App (`/frontend/driver.html`):** English (`EN`), Spanish (`ES`), and French (`FR`) support; 4-digit PIN verification.
- **Checkout & Order Status:** Zelle and Wise instructions preserved; chargeback and `Standard (80%)` wording removed.

## 3. Incomplete Features & Known Bugs
- **Reusable referral automation (T-022):** The insurance provider leads and rep guidance are ready, but no consumer referral pass, provider-confirmation flow, or automatic customer feedback is live. The planned engine will support insurance, vehicle dealerships, and other sectors that Dominicans use regularly, expanding from observed local behavior rather than a fixed category list and applying category-specific privacy rules. Build only after partner selection, written data terms, and explicit approval for any schema change.
- **Digital services discovery (T-023):** Sales reps may raise a low-priority option for MAVUNQO to reproduce a provider's existing customer process digitally through an official link or approved API. This is not a payment-processing commitment: provider rules and payment destinations remain unchanged, and no integration proceeds without a separate agreement and required approval.
- **Live UI Bugs (from browser QA):**
  - Landing page `/` shows no business cards until a category or search is clicked.
  - `AI Concierge` floating button overlaps `Admin Portal` footer link.
  - City dropdown can stay visually on `Cabarete` after returning Home.
  - Embedded Leaflet map tiles render blank in checkout modal.
- **Recommended UI polish after T-012:** Simplify the tall PWA action strip on small screens, tighten long storefront titles on mobile, add consistent category banners for auto/home/veterinary storefronts, and improve service-card imagery/scannability. These should remain separate, testable tasks rather than being bundled into the hero fix.
- **Email alerts:** Dashboard monitoring works, but SMTP email delivery is not configured. The mailbox provider and an app-specific SMTP credential stored privately in Render are still required. The primary and backup phone numbers are display references only unless an SMS service is separately approved.

## 4. Security & Financial / Infrastructure Risks
- **Critical — Ephemeral Storage on Render Free Plan:** `render.yaml` uses `plan: free` with local SQLite (`mavunqo.db`). Redeploys or restarts on Render will wipe local SQLite data until a **Render Persistent Disk** or **PostgreSQL** is added.
- **2 GB disk audit (no live changes):** Render currently requires a paid web service for persistent disks. A future Blueprint would need a 2 GB disk mounted at `/var/data`, `MAVUNQO_DB_PATH=/var/data/mavunqo.db`, and runtime (not build-time) seeding because the disk is unavailable during builds. Current disk pricing is $0.25/GB/month (2 GB = $0.50/month) plus the required paid compute plan. The disk is single-instance, disables zero-downtime deploys, and cannot be reduced after expansion.
- **Backup requirement before disk activation:** Quiesce application writes; create a timestamped backup with `sqlite3.Connection.backup()`; run `PRAGMA integrity_check`; download an off-platform copy; test restoration against an isolated database; attach the disk using a maintenance deployment; upload the verified database to `/var/data/mavunqo.db`; then start and smoke-test the application. Render's encrypted daily snapshots are retained for seven days, but logical SQLite backups should remain the primary recovery method.
- **No Edge WAF yet:** Cloudflare DNS/WAF/rate-limiting not yet configured.

## 5. Recommended Next Steps & Owner Decisions
1. **Complete joint synthetic rehearsal (`T-020`):** Codex runs the first isolated end-to-end pass; Antigravity independently repeats the same checkpoints and reconciles any difference before sign-off.
2. **Responsive review of deployed T-012:** Inspect representative storefronts at desktop and phone widths and log any category-specific image or title-layout refinements as separate tasks.
3. **Approve Production Persistence (`T-008`):** Choose Render Persistent Disk or Render PostgreSQL before real orders begin; either remains a Level 3 owner decision with recurring cost.
4. **Configure email alerts:** Identify the provider for `admin@mavunqo.com`, create an app-specific SMTP credential, and store it only in Render environment variables.
