# ParcelFlow

Shipment management platform with end-to-end logistics control: a responsive web app for
customers, couriers and administrators.

> Practice and portfolio project. Payments and other external providers are mocked: they look
> real but no real money or data is involved.

## Features

- **Customers:** create shipments (or import up to 500 from a CSV), pick the day (up to 60 days
  ahead), mark them urgent, ask for a photo, a signature or an ID check for adults, cash on
  delivery, pickups and returns; follow each one with its history, how many stops come before it
  and the delivery PIN; rate it; talk with the courier and the warehouse. Online stores add
  webhooks that hear, signed, when their shipments change. Anyone with a tracking code can follow
  it on `/track` without an account.
- **Couriers:** the day's route in order, start and end of the shift with the odometer, loading
  scans, route optimization (PyVRP), delivery with proof (photo, signature, PIN, age check, how a
  cash-on-delivery was paid), failed visits with a photo, and a printable route sheet.
- **Administrators:** receive, assign one by one or by district zones, optimize each courier's
  route, take shipments back to the warehouse; see each courier's load, shift, cash and cost per
  delivery; set how many days recipients' details are kept after delivery, and the server erases
  them by itself every 6 hours (`ERASE_EVERY_MINUTES`; 0 turns it off for a cron with
  `python -m app.erase_personal_data`).
- English and Latin American Spanish UI; countries AR, US and ES with their currencies and time
  zones. The Android app [Reparto](https://github.com/fodorico/reparto) uses the same API.

See [`docs/roadmap.md`](docs/roadmap.md) for the phased plan.

## Stack

FastAPI + SQLAlchemy 2 (async) + PostgreSQL on the backend; React + TypeScript + Vite,
TanStack Query, Tailwind CSS + daisyUI and i18next on the frontend. The frontend API client is
generated from the backend's OpenAPI schema.

## Running it

With Docker (API, web and PostgreSQL):

```bash
cp .env.example .env   # optional: every value has a default
docker compose up --build
```

Open <http://localhost:8080> (change it with `WEB_PORT`). The API applies its database
migrations on start.

For development, run the database with `docker compose up db`, then:

```bash
cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload
cd frontend && npm install && npm run dev   # http://localhost:5173, proxies /api to :8000
```

## Checks

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd frontend && npm run lint && npm run format:check && npm run typecheck && npm test && npm run test:e2e
npm --prefix frontend run api:generate   # after any backend API change
```

Backend tests start PostgreSQL with Testcontainers (Docker required) once per run. Playwright
tests mock the API in the browser, so they need no backend.
