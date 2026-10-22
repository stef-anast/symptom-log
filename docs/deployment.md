# Deploy to Vercel with PostgreSQL

SymptomLog uses Vercel's native Django integration and Neon managed PostgreSQL. Local development continues to use SQLite when `DATABASE_URL` is absent. Both direct and pooled Neon URLs have been verified from local development; live Vercel verification remains pending.

The repository's `pyproject.toml` selects `config.wsgi:application`. Vercel installs the locked Python dependencies, runs `collectstatic`, serves the collected files through its CDN, and runs Django as a Python function. No additional application server, static-file middleware, or frontend build is needed. See the [Vercel Django documentation](https://vercel.com/docs/frameworks/full-stack/django) and [Python runtime documentation](https://vercel.com/docs/functions/runtimes/python).

## 1. Prepare PostgreSQL

Create a dedicated database with a managed PostgreSQL provider, preferably in the same region as the Vercel function. Use the provider's TLS connection URL. A transaction-pooled URL is suitable for runtime traffic; for example, [Neon's Django guide](https://neon.com/docs/guides/django) describes its pooled connection setup. No provider-specific SDK is required.

The application uses `CONN_MAX_AGE=0`, disables server-side cursors for transaction-pool compatibility, and sets a ten-second connection timeout. Production requires TLS (`sslmode=require`, `verify-ca`, or `verify-full`); preserve any stronger TLS parameters supplied by the provider. URL-encode special characters in credentials, or copy the provider-generated URL directly.

Use Neon's pooled URL as Vercel's `DATABASE_URL` and its direct URL as the `DATABASE_URL` in your local migration environment file. The application reads only `DATABASE_URL`; `DATABASE_URL_POOLED` is not read automatically. Copy the appropriate URL from Neon's Connect dialog, preserving all supplied security parameters.

Use separate databases or database branches for Production and Preview. Preview deployments must never receive the production database URL. Choose a provider plan with the backup and restore capabilities you need, and verify those settings before sharing the application.

## 2. Configure the Vercel project

Import the Git repository into Vercel with its root directory set to the repository root. Select Django if automatic framework detection does not select it. Keep the framework's default install/build/output settings. The project pins Python 3.13 and includes `uv.lock`.

Set these environment variables for **Production**:

| Variable | Value |
| --- | --- |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_SECRET_KEY` | A unique random secret generated below |
| `DJANGO_ALLOWED_HOSTS` | Your stable production hostname, such as `symptomlog.vercel.app`; add a custom hostname separated by a comma if used |
| `DATABASE_URL` | The production PostgreSQL URL, including its TLS options |
| `DJANGO_TIME_ZONE` | `UTC`, or another IANA timezone such as `Europe/Athens` |

Generate a secret locally; copy its output into Vercel's environment settings and your ignored production environment file:

```powershell
uv run python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Keep secrets out of Git and screenshots. Vercel sets `VERCEL=1` and `VERCEL_URL`; settings add only that exact deployment hostname to the allowlist and trust Vercel's forwarded HTTPS header. Same-origin forms do not require `DJANGO_CSRF_TRUSTED_ORIGINS`. If a deliberate cross-origin setup is introduced, list only its exact trusted HTTPS origins.

Configure **Preview** separately with its own secret and database URL. A stable preview alias, if used, must also be listed in its `DJANGO_ALLOWED_HOSTS`. Do not use `*` or `.vercel.app` to allow every Vercel project.

## 3. Apply migrations deliberately

Create a local `.env.production` file with the same variables as Production. This filename is ignored by Git and excluded from the deployment bundle. Quote values containing `#` in environment files. Do not set `VERCEL=1` in this local file.

Use a direct database URL for this step if the provider requires it for schema changes. From the revision you intend to deploy, run:

```powershell
uv sync --locked
uv run --env-file .env.production manage.py check --deploy --fail-level WARNING
uv run --env-file .env.production manage.py migrate --plan
uv run --env-file .env.production manage.py migrate
```

Check the target database before applying migrations. For later releases, review changes and take a provider snapshot/backup first. Migrations run explicitly once per release; they are not run during function startup or every preview build. Use backward-compatible schema changes when old and new deployments may overlap. Apply the same process independently to the Preview database.

Optionally add synthetic observations with:

```powershell
uv run --env-file .env.production manage.py seed_demo --username demo
```

The command prompts for a password and creates a regular user with fourteen fictional entries. It leaves an existing username unchanged. Do not publish credentials for an account whose entries you want to preserve; visitors can register separate demonstration accounts.

## 4. Deploy and verify

Deploy the prepared revision through Vercel. Confirm the build detects Django and collects static files. If using Git integration, the first import may build before the database is migrated; redeploy after the configuration and migration steps are complete.

On the deployed HTTPS site:

1. Register and log in with two fictional accounts.
2. Create, edit, filter, and delete an entry; verify that the second account cannot access the first account's entries, including by changing a URL's entry ID.
3. Confirm the chart renders and its data table works. Check mobile layout and the locally served CSS/JavaScript assets.
4. Log out, then log back in. Redeploy and confirm entries persist in PostgreSQL.
5. Verify a missing entry returns the friendly 404 page and server errors do not display debug information.
6. Confirm `/admin/` returns 404. The Django admin application and its routes are disabled; use management commands for account maintenance.

Production enables secure cookies, HTTPS redirects, and one-year HSTS including subdomains and the preload directive. Use a hostname whose subdomains are all HTTPS-ready; this setting does not itself submit the domain to a browser preload list. Vercel's HTTPS forwarding prevents redirect loops. If moving to another host, review the proxy trust setting first.

The filesystem is not used for persistent production data. There are no uploads, background jobs, or scheduled tasks. Sessions and journal entries live in PostgreSQL; static assets live on the Vercel CDN.

## Verification before a release

Run the normal tests against SQLite using the README commands. Also run them against a **disposable PostgreSQL database**, using a separate ignored `.env.test-postgres` file with `DJANGO_DEBUG=true`, a local test secret, and that database's URL:

```powershell
uv run --env-file .env.test-postgres manage.py test --noinput
```

Django creates and drops a test database; the test database role needs `CREATEDB`. Never point this command at the production database or use production credentials. Run the full suite against PostgreSQL before a release. Local Neon connectivity has been confirmed separately; it does not verify the full suite or the live Vercel runtime.

For local PostgreSQL verification, an optional disposable container is enough. Django still runs through uv on the host; no application image or Compose setup is needed. Start Docker, then run:

```powershell
docker run --name symptomlog-postgres-test --rm -d -p 127.0.0.1:5433:5432 -e POSTGRES_USER=symptomlog -e POSTGRES_PASSWORD=local-test-password -e POSTGRES_DB=symptomlog_test postgres:18
docker exec symptomlog-postgres-test pg_isready -U symptomlog -d symptomlog_test
```

Wait until the readiness command reports accepting connections. Set these values in the ignored `.env.test-postgres` file:

```dotenv
DJANGO_DEBUG=true
DJANGO_SECRET_KEY=local-postgres-test-only-do-not-use-in-production
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,[::1]
DJANGO_TIME_ZONE=UTC
DATABASE_URL=postgresql://symptomlog:local-test-password@127.0.0.1:5433/symptomlog_test?sslmode=disable
```

Run the PostgreSQL test command above. These credentials and disabled TLS are only for this disposable database bound to localhost. The image's initial user can create Django's test database. No manual migration step is needed before `manage.py test`; the test runner applies migrations itself.

When finished, stop the disposable container:

```powershell
docker stop symptomlog-postgres-test
```

The `--rm` flag removes the container and its anonymous data volume when stopped. See the [official PostgreSQL image documentation](https://hub.docker.com/_/postgres).

You can check production static-file collection locally without connecting to the database:

```powershell
uv run --env-file .env.production manage.py collectstatic --noinput
```

`staticfiles/` is generated and ignored. Vercel performs collection again during its build. Consult Django's [deployment checklist](https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/) when changing these settings.
