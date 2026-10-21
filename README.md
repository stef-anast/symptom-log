# SymptomLog

A small, server-rendered Django journal for recording fictional symptoms, browsing history, and viewing severity over time. It demonstrates Django authentication, model/forms validation, ownership checks, ORM queries, templates, migrations, and tests.

**Use synthetic data only.** This portfolio demonstration is not a medical product. It provides no diagnosis, treatment recommendations, or claims of clinical validity.

## Run locally

Prerequisites: [uv](https://docs.astral.sh/uv/getting-started/installation/), Git, and Python 3.13. uv can install Python if needed. No Node.js installation or frontend build is required.

From the repository root:

```powershell
uv sync --locked
Copy-Item .env.example .env
uv run --env-file .env manage.py migrate
uv run --env-file .env manage.py runserver
```

On macOS/Linux, use `cp .env.example .env` instead of `Copy-Item`. Open <http://127.0.0.1:8000/>, register, and add fictional observations. Stop the server with Ctrl+C.

`.env` is ignored by Git. Django does not load it automatically: uv's `--env-file` option loads it for each command. The example secret is for local development only.

To populate a separate demo account with fourteen fictional observations:

```powershell
uv run --env-file .env manage.py seed_demo --username demo
```

The command prompts for a password, applies Django's password validators, and creates a regular account. It leaves an existing username unchanged, including its password and entries. For automation it also accepts `SYMPTOMLOG_DEMO_PASSWORD` from the environment; never commit a password.

## Verify

```powershell
uv run --env-file .env manage.py check
uv run --env-file .env manage.py makemigrations --check --dry-run
uv run --env-file .env manage.py test
uv run black --check .
```

Format Python with `uv run black .`. Run a specific module with, for example, `uv run --env-file .env manage.py test journal.tests.test_views`.

Tests cover account and entry workflows, cross-user isolation, privilege-field tampering, CSRF, safe HTTP methods, login redirects, validation and database severity constraints, HTML/JSON escaping, date/time boundaries and daylight-saving transitions, pagination, chart limits, query counts, demo seeding, and deployment configuration. SQLite is the default test backend; see the deployment guide for testing with disposable PostgreSQL.

The full 98-test suite has passed locally against both SQLite and PostgreSQL 18. Production security checks and static-file collection also pass. The live Vercel deployment and managed PostgreSQL connection remain to be verified.

## Architecture

```text
config/                 Environment-aware settings, root URLs, WSGI/ASGI
journal/
  models.py             SymptomEntry and database constraints/index
  forms.py              Authentication, entry, and date-filter forms
  views.py              Request handling and owner-scoped ORM queries
  urls.py               Named application routes
  migrations/           Committed schema history
  management/commands/  Synthetic demo data command
  tests/                Django test suite
templates/              Shared layout, account pages, journal pages
static/                 Small CSS file and Chart.js configuration
docs/deployment.md      Vercel and PostgreSQL release instructions
```

The stack is Python 3.13, Django 6.1.2, Django templates, Bootstrap 5.3.8, and Chart.js 4.5.1. `pyproject.toml` declares dependencies; `uv.lock` records reproducible versions. Production adds Psycopg and `dj-database-url` for PostgreSQL. There is one Django app and no API, service layer, task queue, or frontend framework.

### Authentication and ownership

Registration uses Django's `UserCreationForm`, login uses `LoginView`/`AuthenticationForm`, and logout uses a CSRF-protected POST to `LogoutView`. Django provides password hashing, password validation, sessions, and safe handling of login redirects. No email address is collected.

All entry pages require authentication. Every history query and edit/delete lookup filters by `request.user`; another user's entry and an unknown ID both return 404. Owner and creation time are excluded from editable form fields. The create view assigns ownership on the server. Private pages have cache-control headers that prevent storing their content. Mutations use CSRF-protected POST followed by redirect; deletion requires a confirmation page.

| URL | Behavior |
| --- | --- |
| `/` | Introduction and account/journal navigation |
| `/accounts/register/` | Register and redirect to login |
| `/accounts/login/` | Log in |
| `/accounts/logout/` | Log out through POST |
| `/entries/` | History, date filters, and severity chart |
| `/entries/new/` | Create an entry |
| `/entries/<id>/edit/` | Edit an owned entry |
| `/entries/<id>/delete/` | Confirm and delete an owned entry |

### Data and validation

`SymptomEntry` stores an owner, symptom name (up to 100 characters), severity (1-10), recorded datetime, optional notes (up to 2,000 characters), and creation timestamp. The recorded time defaults to now and remains editable; creation time is set once. Deleting a user deletes their entries.

The `ModelForm` validates submitted input on the server. Model validators reject whitespace-only names, oversized notes, and invalid severity. A database check constraint also enforces severity bounds when Python validation is bypassed. Django does not call `full_clean()` automatically during `save()` or queryset updates; text validation therefore belongs to the model/form boundary. SQLite does not enforce text column length limits.

Entries sort by recorded time descending, then ID descending for stable ties. A composite owner/time/ID index supports the main query. History uses twenty entries per page; pagination preserves date filters.

### Dates and visualization

Django stores timezone-aware timestamps. Inputs and displayed dates use the configured application timezone, shown beside the controls. The default is UTC; this deliberately small application does not have individual user timezone preferences. Django rejects ambiguous or nonexistent local times during daylight-saving transitions.

Date filters accept `YYYY-MM-DD`. The start bound is inclusive local midnight; the end bound is exclusive midnight after the selected end date. This includes the entire end day, respects daylight-saving changes, and uses timestamp comparisons suitable for the index. Invalid/reversed filters display errors and no results.

The Chart.js scatter plot shows the latest 100 matching observations in chronological order, independently of the current history page. A notice discloses truncation. Points use elapsed-time spacing and numeric severity; different symptoms have no connecting lines or aggregation. Tooltips identify the symptom, time, and severity.

Django's [`json_script` filter](https://docs.djangoproject.com/en/6.1/ref/templates/builtins/#json-script) safely transfers chart data to JavaScript. A numeric timestamp axis and native `Intl.DateTimeFormat` avoid a date-adapter dependency. The chart adds one bounded query loading only its required fields. A populated history page performs five queries: session, user, matching count, chart observations, and paginated entries.

An expandable HTML table provides exact chart values and overlapping observations. It remains open if JavaScript or the chart CDN fails. The chart has an accessible name/description; severity is always shown numerically as `N/10`. Forms have labels and validation feedback, navigation has a skip link, and keyboard focus stays visible.

### Styling

Bootstrap supplies responsive layout and standard components. It is loaded from a version-pinned jsDelivr URL with Subresource Integrity. Source Sans 3 loads from Google Fonts with `display=swap` and system-font fallbacks. Chart.js is also version-pinned on jsDelivr. A small local stylesheet sets typography, content width, focus styles, and chart height.

External assets require an internet connection. If unavailable, forms and journal workflows remain functional; styling/fonts fall back and chart data remains accessible in its HTML table. There is no Bootstrap JavaScript or CSS build step.

## Configuration

| Variable | Behavior |
| --- | --- |
| `DJANGO_DEBUG` | `true` or `false`; defaults to `false` |
| `DJANGO_SECRET_KEY` | Required; production rejects weak/development keys |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hosts; production rejects empty/wildcard hosts |
| `DJANGO_TIME_ZONE` | IANA application timezone; defaults to `UTC` |
| `DATABASE_URL` | PostgreSQL URL; absent means local SQLite, except Vercel where it is required |
| `DJANGO_DB_PATH` | Optional local SQLite path; defaults to `db.sqlite3` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Optional comma-separated exact trusted origins, including scheme |

## Deploy

Follow [the Vercel and PostgreSQL deployment guide](docs/deployment.md). Vercel runs the WSGI application and serves collected static assets; PostgreSQL persists entries and sessions across deployments. Database migrations are a deliberate release step. Production enforces TLS database connections, secure cookies, HTTPS redirects, and HSTS. Preview deployments use separate database credentials.

The repository includes the deployment configuration. Live deployment verification requires the Vercel project and managed database to be provisioned.

## Scope and interview discussion

The main decisions are conventional Django request handling, explicit owner-scoped queries, form/model/database validation at their respective boundaries, timezone-aware indexed filtering, and a small accessible chart. SQLite keeps local setup simple; PostgreSQL solves persistence and concurrent connections on a serverless host.

The application intentionally omits password reset/email verification, user-specific timezones, advanced analytics, and health integrations. Django's built-in authentication does not provide login throttling; a public deployment should configure the host's request/rate controls. The demonstration is not designed for storing real health information.
