# Environment setup

Start with [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example). Local setup uses an isolated PostgreSQL database or Neon branch, Python 3.12 and Node.js 20 or newer. Copy the examples to ignored local environment files and provide values for your environment.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL application DSN using `postgresql+psycopg://`. Use a pooled Neon endpoint in hosting. |
| `MIGRATION_DATABASE_URL` | Direct PostgreSQL DSN for Alembic. Defaults to `DATABASE_URL` for local use. |
| `APP_ENV` | Set `production` on hosted environments to require Secure refresh cookies and disable public API documentation. |
| `FRONTEND_ORIGIN` | Exact permitted browser origins, comma separated, with no paths. |
| `PUBLIC_FRONTEND_URL` | Browser origin for activation links and password reset emails. |
| `EXPECTED_DATABASE_HOST`, `EXPECTED_DATABASE_NAME` | Optional database target check. Set both to the direct Neon hostname and database name. The app accepts the matching pooled hostname. Alembic requires `MIGRATION_DATABASE_URL` with the direct hostname. |
| `ACCOUNT_MAIL_TRANSPORT` | Set to `mailtrap` for HTTPS live sending on Render Free. Defaults to `smtp` for existing deployments and Email Sandbox. |
| `MAILTRAP_API_TOKEN`, `MAILTRAP_FROM_EMAIL` | Live transactional API token and sender address on a verified Mailtrap sending domain. Set these in Render secrets. |
| `MAILTRAP_REGION` | `global` by default. Set to `eu` for a Mailtrap EU account. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM` | SMTP server with STARTTLS, its port, and sender address when using SMTP. |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | SMTP credentials when the relay requires authentication. |
| `DUFFEL_ACCESS_TOKEN` | Duffel Test Mode credential. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini key and model supporting the Interactions API. |
| `VITE_API_BASE_URL` | Use `/api` behind the Vite or Vercel proxy. |

No JWT signing secret is required because access, refresh and account-link credentials are opaque and validated against hashed values in PostgreSQL. Use a matching local hostname for the browser and Vite proxy. Verify live account email with a real recipient before production cutover. [Mailtrap domain setup](https://docs.mailtrap.io/general/sending-domain)

```sh
cd backend
python -m pip install -r requirements-lock.txt
python -m alembic upgrade head
python -m scripts.bootstrap_admin
python -m uvicorn app.main:app --reload
```

From another terminal, run `npm ci` and `npm run dev` in `frontend`. Use the URL Vite prints. Schedule `python -m scripts.prune_expired_auth` against the application database to prune expired rate-limit buckets, sessions and password links.
