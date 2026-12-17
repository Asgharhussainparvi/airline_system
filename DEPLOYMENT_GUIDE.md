# Deployment guide

## Neon

Create or refresh a staging branch. Use its pooled PostgreSQL URL for application traffic and its direct URL for Alembic. Set `DATABASE_URL` and `MIGRATION_DATABASE_URL` in the migration environment before running the commands below from `backend`.

```sh
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m alembic current
python -m scripts.bootstrap_admin
```

Run the bootstrap command once using the intended deployment database and an authorized administrative operator. In production, first take a restore point and verify the same revision against staging using a copy of the production schema and relevant representative rows. Review [the migration plan](DATABASE_MIGRATION_PLAN.md) for ownership and rollback.

## Render

Use the existing backend service. Set its root directory to `backend`, build command to `pip install -r requirements-lock.txt`, and start command to `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --no-access-log`. Use `/health` for the process health check and smoke-test `/ready` to verify database connectivity. Apply the database migration separately before the new application start command. Configure Python 3.12, `APP_ENV=production`, and the environment in [environment setup](ENVIRONMENT_SETUP.md). `render.yaml` records equivalent settings for infrastructure review. Apply changes in the existing service settings.

Render Free spins down on inactivity. Measure cold and warm log timings separately. An always-on instance is appropriate for production with predictable first-response requirements. [Render free instances](https://render.com/docs/free)

## Vercel

Use the existing Vite project with `frontend` as its root, `npm run build` as its build command and `dist` as its output directory. Set `VITE_API_BASE_URL=/api`. `vercel.json` routes the public production hostname to the production Render service and Preview hostnames to the staging Render service. Update the production hostname match if the public domain changes. Set `FRONTEND_ORIGIN` to the corresponding HTTPS frontend URL on each Render service. Confirm a direct refresh of `/customer/profile` loads the SPA. Verify cookie rotation and sign out through the HTTPS frontend URL, including disabled third-party cookies. Frontend and backend versions must be cut over together because the shared demo login was replaced. [Vercel rewrites](https://vercel.com/docs/routing/rewrites)

Keep production credentials in hosting provider settings. This branch retains Duffel Test Mode and accepts test tokens only.
