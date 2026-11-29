# MAVUNQO — Project Owner Report (`REPORT.md`)

## 1. Overall Project Status
- **Application:** Core directory, storefronts, WhatsApp ordering, `/outreach` portal, `/driver`, `/dispatcher`, and `/admin` are operational locally.
- **T-010 placeholder retirement:** The owner reports pushing the initial retirement commit (`d3de19e`). Codex completed the follow-up test-only fixtures and regression coverage locally; these follow-up edits have not been pushed or deployed by Codex.

## 2. Completed & Verified Features
- **Backend API & Ordering:** `POST /api/orders` HTTP 500 fixed. On 2026-11-29, the original 41 tests passed in 4.423s; the final 43-test suite (including two retirement regressions) passed in 6.168s.
- **Retired placeholders:** Fresh production seeds omit Sosúa Ocean View Villa Rentals and Caribe Fix Auto & AC. Existing rows are suspended with requests disabled, preserving services and historical transactions. Test-only equivalents live outside production seeding. Montellano Oasis Massage was not changed.
- **Sales Outreach (`/outreach`):** 73 verified DR leads seeded, `📍 Near Me` GPS sorting, `▶ Play Audio Walkthrough`, `🤝 In-Person Visit`, `📞 Specialist Callback`, B2B/SaaS pitch, and staff auto-redirect on `/login`.
- **Driver App (`/frontend/driver.html`):** English (`EN`), Spanish (`ES`), and French (`FR`) support; 4-digit PIN verification.
- **Checkout & Order Status:** Zelle and Wise instructions preserved; chargeback and `Standard (80%)` wording removed.

## 3. Incomplete Features & Known Bugs
- **Live UI Bugs (from browser QA):**
  - Landing page `/` shows no business cards until a category or search is clicked.
  - `AI Concierge` floating button overlaps `Admin Portal` footer link.
  - City dropdown can stay visually on `Cabarete` after returning Home.
  - Embedded Leaflet map tiles render blank in checkout modal.

## 4. Security & Financial / Infrastructure Risks
- **Critical — Ephemeral Storage on Render Free Plan:** `render.yaml` uses `plan: free` with local SQLite (`mavunqo.db`). Redeploys or restarts on Render will wipe local SQLite data until a **Render Persistent Disk** or **PostgreSQL** is added.
- **2 GB disk audit (no live changes):** Render currently requires a paid web service for persistent disks. A future Blueprint would need a 2 GB disk mounted at `/var/data`, `MAVUNQO_DB_PATH=/var/data/mavunqo.db`, and runtime (not build-time) seeding because the disk is unavailable during builds. Current disk pricing is $0.25/GB/month (2 GB = $0.50/month) plus the required paid compute plan. The disk is single-instance, disables zero-downtime deploys, and cannot be reduced after expansion.
- **Backup requirement before disk activation:** Quiesce application writes; create a timestamped backup with `sqlite3.Connection.backup()`; run `PRAGMA integrity_check`; download an off-platform copy; test restoration against an isolated database; attach the disk using a maintenance deployment; upload the verified database to `/var/data/mavunqo.db`; then start and smoke-test the application. Render's encrypted daily snapshots are retained for seven days, but logical SQLite backups should remain the primary recovery method.
- **No Edge WAF yet:** Cloudflare DNS/WAF/rate-limiting not yet configured.

## 5. Recommended Next Steps & Owner Decisions
1. **Review and push T-010 follow-up:** Test-only fixture restoration, retirement regressions, and CI coverage are locally complete.
2. **Approve Production Persistence (`T-008`):** Choose Render Persistent Disk or Render PostgreSQL; either remains a Level 3 owner decision with recurring cost.
3. **Before any persistence change:** Capture, download, integrity-check, and restore-test a SQLite backup. Do not attach the disk until the maintenance/upload sequence is approved.
