# Repository audit

Baseline is Git revision `4368979`. The existing backend is a FastAPI application with synchronous SQLAlchemy sessions, PostgreSQL, six Alembic revisions, and separate customer, airline, flight, booking and assistant routers. The checked-in starter SQL, ERD, backlog and starter OpenAPI describe earlier proposals. Use the Alembic chain and FastAPI-generated OpenAPI as the schema and route authorities.

| Area | Verified in source |
| --- | --- |
| Identity | The original `app/main.py` checked a single demo password. `App.jsx` reused that password from sessionStorage on every request. |
| Access | Customer and booking routes originally returned global records. Assistant conversations and drafts were looked up by UUID alone. |
| Booking | Existing Duffel Test Mode hold workflow includes local intent, idempotency, explicit AI approval, recovery after ambiguous outcomes, and read-only reconciliation. A successful hold is distinct from a paid order or issued ticket. |
| Data | Existing tables are customers, airlines, bookings, passengers, conversations and drafts. Legacy booking totals are provider strings. Customer emails are nullable and nonunique. |
| AI | Gemini receives bounded tool rounds with flight search as its available tool. The orchestrator contains a duplicate tool-result sanitizer. Conversations are persisted in JSON. |
| UI | React renders one workspace with component-local navigation. Its dashboard uses lengths of fetched arrays. The initial bundle is 399.76 kB before compression. |
| Infrastructure | README describes Vercel, Render and Neon. Existing Vite proxy and CORS settings are checked in. Live hosting configuration and database state were outside the baseline audit. |
| QA | The baseline Vite production build completed. Oxlint exited successfully with six warnings, including four undefined icon references. The original 119 backend tests passed on an isolated PostgreSQL instance after restoring a portable Python 3.12 runtime. |

See [security](SECURITY_AUDIT.md), [performance](PERFORMANCE_AUDIT.md), and [implementation](IMPLEMENTATION_PLAN.md).
