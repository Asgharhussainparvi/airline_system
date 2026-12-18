# AI-Powered Airline Ticketing and Automation System

AirlineAI combines a React travel portal and staff workspace with FastAPI, PostgreSQL, Duffel Test Mode and Gemini. Travelers can search flights, review offers, submit Test Mode holds, check itineraries and contact support. Employees use role-controlled booking, recovery, reporting, finance and customer tools.

## Run locally

Use Python 3.12, Node.js 20 or later, and a dedicated PostgreSQL database. Configure the example environment files following [Environment setup](ENVIRONMENT_SETUP.md).

```sh
cd backend
python -m pip install -r requirements-lock.txt
python -m alembic upgrade head
python -m scripts.bootstrap_admin
python -m uvicorn app.main:app --reload
```

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite. Customer registration and password resets require a configured SMTP relay. Initialize the first administrator through the bootstrap script. Customer registration verifies email before the customer chooses their password. Staff invitations are issued from **Employees**.

## Verification

Use a dedicated database for backend tests. Set `DATABASE_URL` to its application connection and `AIRLINE_MIGRATION_TEST_URL` to an isolated PostgreSQL database where the migration test may create a temporary schema.

```sh
cd backend
python -m alembic upgrade head
python -m alembic check
python -m pytest -q
```

Run `npm run lint`, `npm run build` and `npm test` from `frontend`. Install a Playwright browser with `npx playwright install chromium` or set `PLAYWRIGHT_CHANNEL` to an installed browser channel such as `msedge`. Browser tests mock API responses. Backend integration tests use PostgreSQL and mock the provider calls.

## Deployment

The deployment architecture is Vercel for the SPA, Render for FastAPI and Neon for PostgreSQL. The existing public demo at [AirlineAI](https://airline-system-gilt.vercel.app) uses the deployed release. See the [deployment guide](DEPLOYMENT_GUIDE.md), [migration plan](DATABASE_MIGRATION_PLAN.md) and [production checklist](PRODUCTION_CHECKLIST.md) for rollout. The application health endpoint is `/health`; `/ready` checks the database. Interactive API documentation is available locally at `/docs`.

Duffel Test Mode is used for search, holds, reconciliation and recovery. Test itinerary PDFs document provider holds. Live ticket issuance and real payment processing require separate provider integrations and approval.

## Project records

- [Repository audit](AUDIT_REPORT.md)
- [Implementation plan](IMPLEMENTATION_PLAN.md)
- [Security audit](SECURITY_AUDIT.md)
- [Performance audit](PERFORMANCE_AUDIT.md)
- [Completion report](PROJECT_COMPLETION_REPORT.md)

Academic project developed by Asghar Hussain. Third-party services and libraries remain subject to their respective terms.
