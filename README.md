# SymptomLog

A small, server-rendered Django symptom journal intended to demonstrate practical Django engineering. **Use synthetic data only.** This portfolio demonstration is not a medical product and provides no diagnosis or treatment recommendations.

## Implementation status

Implemented: project configuration, the symptom-entry model and migration, registration, login, logout, responsive Bootstrap templates, and model/authentication tests. Entry management, filtering, and visualization are the remaining milestones.

## Local setup

Prerequisites: [uv](https://docs.astral.sh/uv/getting-started/installation/), Git, and Python 3.13. uv can install Python 3.13 if it is missing.

From the repository root, install the locked dependencies:

```powershell
uv sync --locked
Copy-Item .env.example .env
uv run --env-file .env manage.py migrate
uv run --env-file .env manage.py runserver
```

On macOS/Linux, replace `Copy-Item .env.example .env` with `cp .env.example .env`.

Open <http://127.0.0.1:8000/>. No environment activation is needed. Stop the development server with Ctrl+C.

`.env` is ignored by Git. It is loaded explicitly by uv's `--env-file` option, not by Django. Deployment should inject environment variables directly. The example key is suitable only for local development.

## Verification

```powershell
uv run --env-file .env manage.py check
uv run --env-file .env manage.py makemigrations --check --dry-run
uv run --env-file .env manage.py test
uv run black --check .
```

The model tests cover severity boundaries, database constraints on inserts and updates, required fields, text length limits, timestamps, deterministic ordering, and owner deletion. Authentication tests cover registration validation, password hashing, privilege-field rejection, invalid credentials, inactive users, safe redirects, and POST-only logout. CSRF checks are explicitly enabled for the full account workflow and missing-token rejection tests. Entry permission tests will accompany entry management.

Run an individual test module with:

```powershell
uv run --env-file .env manage.py test journal.tests.test_models
uv run --env-file .env manage.py test journal.tests.test_auth
```

Format Python files with `uv run black .`.

## Architecture

- `config/`: environment-aware settings, root URLs, WSGI and ASGI entry points.
- `journal/`: the symptom-entry model, authentication forms, views, URLs, migrations, and tests.
- `templates/`: shared base template and journal pages.
- `static/`: minimal local CSS for typography, content width, and keyboard focus. Bootstrap supplies the standard components and responsive layout.
- `pyproject.toml` and `uv.lock`: declared dependencies and reproducible resolutions. This is an application, not an installable Python package.

Python is restricted to the 3.13 series to keep local and deployment runtimes aligned. Django's standard authentication, session, CSRF, password validation, and security middleware are enabled. Timestamps use Django's timezone-aware handling, with UTC as the default application timezone.

## Authentication

- `/accounts/register/`: username/password registration using Django's `UserCreationForm`. Successful registration redirects to login with a confirmation message. No email address is collected.
- `/accounts/login/`: Django's `LoginView` and `AuthenticationForm`, with Bootstrap widget styling. Django validates the `next` redirect target to prevent redirects to untrusted sites. The default destination is the home page.
- `/accounts/logout/`: Django's `LogoutView`, invoked by a CSRF-protected POST form in the navigation. GET requests do not log users out.

The built-in user model, session backend, password hashing, and password validators provide the authentication behavior. Form subclasses only add styling and password-manager autocomplete attributes. A small registration view handles user creation; it does not accept user privilege fields. Password reset and email verification are outside this demo's scope.

To try the workflow, start the development server, create a demo account from the home page, log in, and use the navigation's logout button. Journal-entry pages are not available yet.

## Entry model

`SymptomEntry` has an owner, symptom name (up to 100 characters), severity (1–10), recorded datetime, optional notes (up to 2,000 characters), and creation timestamp. Names containing only whitespace are rejected during model validation. Notes use an empty string for no content.

The recorded datetime defaults to the current time and remains editable; creation time is set once. Both use timezone-aware datetimes. Entries sort by recorded time descending, then ID descending to resolve ties. A composite owner/time/ID index supports user-specific chronological history. Deleting a user also deletes their entries.

Severity has both model validators and a database check constraint. Django does not call `full_clean()` automatically on `save()` or queryset updates: the database therefore rejects out-of-range severity even when Python validation is bypassed. Text validation belongs to model/form validation; SQLite does not enforce these text length limits. Future entry forms will use `ModelForm` to run server-side validation.

Ownership is a required relationship, not an authorization mechanism by itself. Views will explicitly filter entries by the authenticated owner. This milestone does not expose entry data through any page.

## Styling

[Bootstrap 5.3.8](https://getbootstrap.com/docs/5.3/getting-started/introduction/) is loaded as a version-pinned stylesheet from jsDelivr, with Subresource Integrity verification. Use Bootstrap's standard form, button, table, and layout classes in Django templates. No Node.js installation, CSS build step, or Bootstrap JavaScript is required.

The browser needs an internet connection to load Bootstrap. If the CDN is unavailable, the page remains readable but loses its Bootstrap styling. Bootstrap can be self-hosted through Django static files later if offline operation becomes a requirement.

[Source Sans 3](https://fonts.google.com/specimen/Source+Sans+3) is loaded from Google Fonts in weights 400, 500, 600, and 700. Bootstrap's shared font variable applies it throughout the interface. `display=swap` keeps text visible while the font loads, and system fonts provide a fallback if Google Fonts is unavailable.

## Configuration

| Variable | Behavior |
| --- | --- |
| `DJANGO_DEBUG` | `true` or `false`; defaults to `false` |
| `DJANGO_SECRET_KEY` | Required; production rejects weak and development keys |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hosts; production requires explicit hosts |
| `DJANGO_TIME_ZONE` | Application timezone; defaults to `UTC` |
| `DJANGO_DB_PATH` | SQLite path; defaults to `db.sqlite3` in the project root |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated origins, including scheme, if required by the hosting setup |

## Deployment direction

The initial target is one WSGI instance with HTTPS and persistent storage for SQLite. Production defaults enable HTTPS redirects and secure session/CSRF cookies. TLS termination and proxy settings must be configured for the chosen host; forwarded headers must only be trusted from a controlled proxy.

The production server, static-file serving, persistent-volume setup, backups, deployment checks, and provider-specific instructions will be completed in the deployment milestone. This foundation is not yet a deployable release. Do not use Django's development server for production.

If the host uses ephemeral storage or multiple application instances, use managed PostgreSQL instead of a local SQLite file.
