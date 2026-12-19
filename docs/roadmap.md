# Roadmap

Phased MVP. Each phase should be usable end to end before moving on.

| # | Phase | Status |
|---|---|---|
| 0 | Project setup | In progress |
| 1 | Foundation | In progress |
| 2 | Core shipment flow | Not started |
| 3 | Operations | Not started |
| 4 | Real-time tracking and routes | Not started |
| 5 | Integrations | Not started |
| 6 | Reports and metrics | Not started |

## 0. Project setup

- [x] Name, folder, docs and rules.
- [x] Private GitHub repo.
- [x] Scaffold with starter v2: backend (health check), frontend (home page in `en` and
  `es-419`, language and theme switchers), docker-compose, CI.
- [x] Make the repo public and protect `main` with `scripts/protect-main.sh`.
- [x] Public repo hardening (same settings as `claude-platform-101`). Interaction limits expire
  on 2027-05-09: renew them.
- [ ] Structured JSON logs + OpenTelemetry and Sentry (starter v2 items not in the reference app).

## 1. Foundation

Split into small PRs:

- [x] i18n (`en`, `es-419`) in the frontend (done in stage 0).
- [ ] **Auth and roles** (`feat/auth-and-roles`): email + password (Argon2, httpOnly session
  cookie), roles customer / courier / admin, customer self sign-up, admins create any account,
  role-protected panels, demo accounts per country with one-click login.
- [ ] Email verification and password reset, with a mocked email provider and a dev inbox.
- [ ] Magic link login.
- [ ] Sign in with Google (optional: enabled only when OAuth credentials are configured).
- [ ] Two-factor authentication (TOTP authenticator app, recovery codes).
- [ ] Money model (minor units + ISO 4217, one currency per country) and locale formatting.
- [ ] Base layouts for the three roles, responsive; admin user management screen.
- [ ] Hardening: login rate limiting, expired session cleanup, user language in emails.
- [x] Bearer tokens for native clients (`feat/bearer-tokens`): `/api/auth/token`, `/api/auth/demo-token`.

## 2. Core shipment flow

- [x] Shipments API (`feat/shipments-api`): customer creates a shipment (address and delivery
  time window), status machine with history (created, in warehouse, assigned, out for delivery,
  delivered, failed), each role sees its own slice.
- [x] Shipment screens in the web (`feat/web-shipments`): the customer creates shipments
  (address and delivery window) and follows their history with the proof of delivery; the
  courier works their route in stop order; the admin receives, assigns within each vehicle's
  room and returns shipments, and sees the fleet's load.
- [x] Clear error messages in the web (`feat/clear-errors`): every API error says what happened
  and what to do; a server that doesn't answer shows a retry page instead of the login page; a
  session that ends mid-use sends the user to log in with a note; a screen that breaks shows a
  reload page; a proof file that can't load says so.
- [x] Messages about a shipment (`feat/shipment-messages`): its customer, its courier and the
  admins of its country talk in one conversation per shipment, in the web and the Android app;
  quick replies, and a count of new messages on each shipment.
- [x] Delivery PIN and rating (`feat/pin-and-rating`): each new shipment gets four digits its
  customer passes on and the courier asks for to deliver (`wrong_pin` otherwise); the courier
  never sees them. The customer rates a delivered shipment 1 to 5 with an optional comment.
- Pickup address and pickup window (today a shipment only has where it goes).
- Instant quote from admin-defined rates.

## 3. Operations

- [x] API: admin receives, assigns (within the courier's vehicle capacity) and returns shipments; courier starts, delivers (who received
  it, optional location), fails with a reason, retries and undoes their last mark.
- [x] API: proof-of-delivery photo and signature upload (JPEG or PNG, up to 5 MB) behind a
  storage interface (a folder, a Docker volume in compose); a courier's mark sent late keeps the
  time it was made.
- Rate management; user management.
- Courier web app and Android app (Reparto): assigned jobs, status updates, proof of delivery
  (signature + photo).
- In-app notifications of new jobs.

## 4. Real-time tracking and routes

- Courier location sharing from the browser; live map for customer and admin.
- Route optimization for the courier's jobs.
- Map provider behind an interface (see open questions).

## 5. Integrations (mocked)

- Payment gateway mock (checkout, success/failure, refunds).
- Email / SMS / push notifications (mock providers + dev inbox).

## 6. Reports and metrics

- Admin performance metrics (deliveries, times, couriers).
- Reports and data export (CSV / Excel).
