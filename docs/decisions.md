# Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-11-08 | Project name: ParcelFlow (`parcelflow`) | Chosen by Claude; the owner had no preference |
| 2026-11-08 | Practice and portfolio project, based on a real client brief | Learning goal; no real client delivery |
| 2026-11-08 | All payments are mocked, but must look real | No real money involved; keep a provider interface for a future real gateway |
| 2026-11-08 | Web only; the courier app is a responsive web app, no native/store app | Practice scope |
| 2026-11-08 | UI in English and Latin American Spanish (`es-419`) | Owner's request |
| 2026-11-08 | Start with local shipments only; national and international later | Incremental scope |
| 2026-11-08 | Multiple currencies supported from the start | Owner's request |
| 2026-11-08 | Stack: starter project v2 | Workspace default for new full-stack apps |
| 2026-11-08 | Currencies: ARS, USD and EUR | The basic set the owner wants first |
| 2026-11-08 | Operating areas are defined per country | Owner's choice for "local" shipments |
| 2026-11-08 | Demo countries: Argentina, United States and Spain | Owner's choice |
| 2026-11-08 | Each country sets its currency: Argentina → ARS, United States → USD, Spain → EUR | Owner's choice; a shipment is priced in its country's currency |
| 2026-11-08 | A "local" shipment is any shipment inside one country, across its administrative divisions (provinces/states, municipalities, cities); never across countries | Owner's definition; cross-border shipments are the "international" phase |
| 2026-11-08 | Maps: OpenStreetMap-based provider instead of Google Maps | Free, no API key or billing account; kept behind an interface |
| 2026-11-08 | Public repository | Owner's request: public repos get rulesets and GitHub features on the free plan |
| 2026-11-08 | i18n with i18next + react-i18next; translation keys typed from the English file, and a test checks every locale has the same keys | Missing or misspelled texts fail the build instead of showing raw keys |
| 2026-11-08 | Any Spanish browser locale (es, es-AR, es-MX…) maps to `es-419`; anything else to `en` | Only two UI languages |
| 2026-11-08 | i18next 26 / react-i18next 17 instead of the new majors (27 / 18) | The new majors were released 1–2 days before; Dependabot will propose them once they settle |
| 2026-11-08 | No LLM SDK in the backend (starter v2 lists `anthropic`) | No feature needs it yet |
| 2026-11-08 | Web served on host port 8080 (`WEB_PORT`); the `claude-platform-101` containers were stopped to free it | Owner's request |
| 2026-11-09 | Auth: email + password with Argon2id; server-side sessions (random token in an httpOnly, Secure, SameSite=Lax cookie; only its SHA-256 stored) instead of JWTs | Logout and account blocking take effect immediately; nothing secret lives in the browser |
| 2026-11-09 | CSRF: SameSite=Lax cookie + JSON-only API | Cross-site forms can't send the cookie on POST, and JSON bodies need a CORS preflight |
| 2026-11-09 | Login answers the same (`invalid_credentials`) for unknown email, wrong password, blocked account or password-less account, and always runs one Argon2 verification | Doesn't reveal which emails have an account |
| 2026-11-09 | Customers sign up themselves; couriers and admins are created by an admin | Realistic access control |
| 2026-11-09 | "As complete as possible" login, split into PRs: password → email verification/reset → magic link → Google → 2FA | Owner asked for the most complete option; small PRs are easier to review |
| 2026-11-09 | Demo mode (`DEMO_MODE`, on in docker compose): 9 demo accounts (3 roles × 3 countries) with no password, reachable only through a one-click demo login | Visitors can try every role; demo accounts can't be used with a password |
| 2026-11-09 | The API answers errors with codes (`detail: "email_taken"`), translated by the frontend | One place for texts, in both languages |
| 2026-11-09 | Enums stored as VARCHAR + CHECK constraint, not PostgreSQL enums | Adding a value is a simple migration |
| 2026-11-09 | Countries and their currency/default language live in code (`backend/app/countries.py`), not in a table | Fixed small set; no admin editing needed yet |
| 2026-11-09 | Light theme (nord) error and link texts mixed with the text color (`text-error-readable`, `link-readable`) | Nord's colors fail WCAG AA contrast for small text |
| 2026-12-18 | Drop "web only": the API also serves native clients, starting with the Android app Reparto | Owner's choice: one API for the web and the app |
| 2026-12-18 | Native clients log in with `POST /api/auth/token` and send `Authorization: Bearer <token>`; the token is the same opaque server-side session as the cookie (only its SHA-256 stored), not a JWT | Logout and blocking still take effect at once; no CSRF risk, since a browser never sends the header by itself |
| 2026-12-18 | Shipment and event ids are UUIDs; the client may choose them, and sending the same one again returns the stored result | The Android app can retry after losing the connection without creating a shipment or applying an action twice |
| 2026-12-18 | Each event has a position per shipment (unique), and a change locks the shipment row | Two changes racing for the same shipment can't both be saved; the loser gets `concurrent_change` |
| 2026-12-18 | A courier can undo only their own last delivered or failed mark, which deletes that event; everything else is append-only | Same rule as the Android app: fixes a wrong tap without hiding anything else |
| 2026-12-18 | Admins see and manage the shipments of their own country, and assign only active couriers of that country | Shipments never leave their country, and each demo country has its own admin |
| 2026-12-18 | Shipments store `price_minor` + `currency` but the price stays empty until admin-defined rates exist | Money in minor units from the start; no made-up prices |
| 2026-12-18 | A test compares the migrated database with the models | A hand-edited or missing migration fails CI instead of production |
| 2026-12-18 | Couriers have an optional vehicle (motorbike, car, van), plate and capacity in packages; an assignment that doesn't fit answers `courier_full`; demo couriers ride a motorbike that takes 20 | Same rule as the Android app: every package on the route counts until it's delivered |
| 2026-12-18 | Proof files live behind a `ProofStorage` interface: a folder by default (a Docker volume), memory or an object store later; the event keeps only each file's media type | Same rule as every outside service; the database stays small and the files can move |
| 2026-12-18 | A proof is a JPEG or PNG of up to 5 MB, recognized by its first bytes, served with `nosniff` to anyone who can see the shipment; only the courier who delivered can attach or replace it, and undoing the delivery deletes it | Nothing a browser could run is ever stored or served |
| 2026-12-18 | A courier action may carry `at`, when it was done; the server keeps it between the previous event and now | A phone that was offline records the real time without being able to reorder the history or set a future date |
| 2026-12-18 | Each role's panel is its shipment workspace, under the same greeting: lists are read again every 15 seconds, and every change reads them again at once | No live channel yet; 15 s is what the Android app polls too |
| 2026-12-18 | Proof images load straight from the API with the session cookie (`<img src>`), not through JavaScript | The browser caches them and the API's checks still apply |
