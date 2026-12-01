# MAVUNQO Developer Ecosystem Brief

## Why MAVUNQO Exists

MAVUNQO is not intended to be only a business directory. It is a mobile-first local-services ecosystem for the Dominican Republic that helps residents, visitors, expats, merchants, sales representatives, and delivery workers complete useful activity in one connected system.

The long-term goal is a self-reinforcing loop:

1. Useful local information and services bring people to MAVUNQO.
2. Visitors discover verified businesses and complete requests, bookings, or orders.
3. Businesses receive customers, digital operations, and practical guidance.
4. Better business participation makes MAVUNQO more useful.
5. Measured referrals support future advertising and partnership revenue without pretending MAVUNQO provides regulated services itself.

MAVUNQO should digitize a provider's existing process with its approval. It should not silently change the provider's rules, hold funds without authorization, claim professional expertise it does not have, or publish an unverified business as a partner.

## Ecosystem Map

### 1. Local discovery and trusted storefronts

- Searchable businesses by category and North Coast location.
- Public storefronts with services, products, hours, prices, contact methods, and category imagery.
- Only owner-verified businesses belong in production storefront seeding.
- Real businesses that have not agreed to participate remain private sales leads, never public partners.
- Customer-facing Dominican prices use `RD`; the internal currency code remains `DOP`.

### 2. Orders, appointments, requests, and delivery

- Food and product ordering.
- Appointment, quote, room, ride, and service-request intake.
- Merchant acceptance and customer status tracking.
- Dispatcher assignment, driver PIN verification, job progression, cash collection, and settlement records.
- Zelle, Wise, bank-transfer, and cash instructions may be displayed only as configured payment options; MAVUNQO must not imply purchase protection that does not exist.

### 3. WhatsApp-first participation

- Direct customer and business contact links.
- Consent-controlled merchant alerts.
- Grounded ordering based on the authoritative MAVUNQO catalog.
- A locally built merchant text-onboarding engine that saves progress, asks category-specific questions, identifies missing information, creates an approval summary, queues two reminders, and escalates stalled cases to the assigned representative.
- Meta Cloud API transport is prepared but remains disabled until the owner configures a verified Meta Business account, approved templates, private credentials, and production activation.
- Bank details, identity documents, contracts, and private customer information do not belong in WhatsApp onboarding.

### 4. MAVUNQO Business Coach

- Cross-industry operational guidance for food, wellness, beauty, lodging, tours, automotive, rentals, legal, veterinary, home services, events, retail, and professional services.
- Food orders receive item-specific packaging guidance for temperature separation, crispness, leaks, sauces, and final checks.
- Auto mode teaches during early use and then eases back; owners can select Always On or Off.
- The tenth Auto visit asks whether guidance should remain enabled before completing the introductory cycle.
- Current coaching is deterministic and built into the application, so it has no separate AI usage charge.

### 5. AI Concierge and local assistance

- Bilingual customer discovery for services, dining, tours, lodging, wellness, culture, and professional services.
- Recommendations are grounded in approved MAVUNQO storefront and service data.
- Owner, driver, and administrator roles receive relevant platform help.
- The current Concierge is database-driven rather than a paid external generative-AI service.
- Its drawer is viewport-constrained, internally scrollable, and always dismissible.

### 6. Sales, outreach, and merchant acquisition

- Private lead inventory assigned between sales representatives.
- Representatives introduce MAVUNQO and confirm interest; automation gathers most onboarding information.
- The assigned representative remains responsible for missing, unclear, unusual, overdue, or regulated cases.
- Outreach messaging must lead with the truth: MAVUNQO digitizes the business's present workflow with its approval and the business keeps control.

### 7. Visitor and expat resources

- The Expat Updates directory links users to official publishers for government, migration, travel-advisory, and local information.
- The initial pilot area is Sosúa, Cabarete, and Puerto Plata.
- MAVUNQO links to authoritative sources and uses disclaimers; it does not present itself as the government or rewrite uncertain reports as fact.
- A future monitored alert feed requires source access, attribution, expiration/correction handling, and human review before activation.

### 8. Insurance-resource partnerships

- Seguros Reservas, Seguros Universal, and Humano Seguros are private outreach prospects, not public MAVUNQO insurers.
- The proposed resource area helps visitors, expats, and residents find licensed providers while the provider controls advice, quotes, premiums, policies, and claims.
- The proposed pilot is free for six months, carries no policy-sale commission, and does not renew automatically.
- If MAVUNQO proves referral value, the provider may later be invited—not forced—to purchase clearly labeled advertising.
- Any paid advertising agreement is separate from policy sales and requires a written provider agreement.

### 9. Referral Pass and outcome measurement

- Planned reusable QR or short-code referral passes for insurance, vehicle dealerships, and other suitable sectors.
- Planned automatic customer follow-up asks whether the visitor contacted the provider, received a quote, purchased, declined, or prefers not to answer.
- The provider may confirm the referral-code outcome.
- Store only the minimal referral result. Never store medical details, diagnoses, premiums, policies, claims, or unrelated personal information.
- This feature is planned, not live, and requires partner selection, written data terms, and approval for its schema.

### 10. Provider-approved digital services hub

- A low-priority sales discovery concept for utilities, banks, dealerships, insurers, and other providers whose customers currently complete repeatable in-person processes.
- The safe first version is a guided link to the provider's official service.
- An in-MAVUNQO integration can be considered only through an official provider API and written approval.
- The provider continues to handle funds and enforce its rules. MAVUNQO does not become a bank or payment agent merely by digitizing navigation and intake.

### 11. Administration, security, and operational health

- Role-based access for administrators, owners, staff, drivers, and customers.
- Security and Listing Health panel for audits, rate-limit blocks, server errors, database status, and listing health.
- Sensitive API and portal responses must not be publicly cached.
- SMTP email alerts are not active until the owner supplies an app-specific credential through private Render environment variables.

## Delivery Status

### Deployed or implemented in the main application

- Directory, search, storefronts, registration, login, and role portals.
- Core order/request, dispatcher, driver, payment-review, and settlement foundations.
- Verified storefront cleanup and private lead separation.
- AI Concierge, cross-industry Business Coach, storefront service imagery, and Dominican-price presentation.
- Security/Listing Health endpoint repair.

### Built and locally verified, but requiring configuration or controlled activation

- WhatsApp-first merchant text onboarding and direct Meta Cloud API adapter.
- Meta webhook credentials, phone-number connection, and templates are not configured.
- Production persistence still requires an owner-approved paid Render service and persistent disk before real orders begin.

### Planned or discovery-only

- Referral Pass and automatic outcome feedback.
- Public visitor/expat insurance-resource experience after partner selection and agreement.
- Live Expat Updates monitoring and alerts.
- Provider-approved digital-service integrations.
- Staging environment for high-risk pre-production testing.

Do not describe planned functionality as live.

## Current Launch Economics

For roughly 100 early users or businesses, the expected technical baseline is small:

- Render starter web service: approximately `$7/month` at the last verified rate.
- A 2 GB persistent disk: approximately `$0.50/month` at the last verified rate.
- Current deterministic Concierge and Business Coach: no separate AI API charge.
- WhatsApp charges depend on Meta message category, destination, and reminder volume.
- A sensible early technical budget is approximately `$10–$25/month`, excluding domain renewal, carrier/SIM charges, and optional paid services.

Always re-check provider pricing before making a purchasing decision.

## Data and Infrastructure Rules

- SQLite remains the current database technology.
- A Render persistent disk moves the same SQLite file to durable storage; it is not a PostgreSQL migration.
- Use `sqlite3.Connection.backup()` and verify `PRAGMA integrity_check` before schema or storage changes.
- Never test against the production database.
- Never commit `.db` files containing customer data, passwords, access tokens, API keys, SMTP credentials, or Meta secrets.
- Treat production deployment, database schema changes, authentication/payment changes, and recurring expenses as owner-approval events under `AGENTS.md`.

## How a Developer Should Contribute

1. Read `AGENTS.md`, `HANDOFF.md`, `TASKS.md`, and `REPORT.md` before starting.
2. Claim one narrow task in `TASKS.md`.
3. Confirm no other developer is editing the same files.
4. Work on a short-lived feature branch for non-trivial work.
5. Use an isolated temporary SQLite database and synthetic information.
6. Run the complete test suite and record the exact result.
7. Document modified files, decisions, risks, and tests in `HANDOFF.md` and `TASKS.md`.
8. Obtain explicit owner approval before deployment or any Level 3 action.

## Recommended First Assignment for a New Developer

Independently audit the locally built WhatsApp onboarding feature without activating Meta or sending messages:

- Verify each category receives appropriate questions.
- Confirm pause, resume, status, approval, reminders, and representative escalation.
- Verify bank details and identity-document requests never appear.
- Confirm unsigned webhooks and unconfigured live traffic are rejected.
- Run the full isolated suite and report discrepancies rather than changing production data.

