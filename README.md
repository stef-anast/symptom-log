# SymptomLog

A small, server-rendered Django symptom journal intended to demonstrate practical Django engineering. **Use synthetic data only.** This portfolio demonstration is not a medical product and provides no diagnosis or treatment recommendations.

## Implementation status

Implemented: project configuration, authentication, symptom-entry creation/history/editing/deletion, date filtering, pagination, severity visualization, Tabler templates, and automated tests. Deployment preparation, demo data, screenshots, and final review remain.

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

Tests cover model and form validation, database severity constraints, account workflows, ownership and privilege-field tampering, cross-user isolation, safe HTTP methods, safe login redirects, CSRF protection, HTML/JSON escaping, date boundaries, daylight-saving transitions, pagination, chart data limits, and query counts. Both account and entry workflows have end-to-end request tests with CSRF checks enabled.

Run an individual test module with:

```powershell
uv run --env-file .env manage.py test journal.tests.test_models
uv run --env-file .env manage.py test journal.tests.test_auth
uv run --env-file .env manage.py test journal.tests.test_forms journal.tests.test_views
```

Format Python files with `uv run black .`.

## Architecture

- `config/`: environment-aware settings, root URLs, WSGI and ASGI entry points.
- `journal/`: the symptom-entry model, authentication/entry/filter forms, views, URLs, migrations, and tests.
- `static/js/trend.js`: a small Chart.js configuration; Django selects the observations and safely serializes chart data.
- `templates/`: shared base template and journal pages.
- `static/`: minimal local CSS for typography, content width, and keyboard focus. Tabler supplies the standard components and responsive layout.
- `pyproject.toml` and `uv.lock`: declared dependencies and reproducible resolutions. This is an application, not an installable Python package.

Python is restricted to the 3.13 series to keep local and deployment runtimes aligned. Django's standard authentication, session, CSRF, password validation, and security middleware are enabled. Timestamps use Django's timezone-aware handling, with UTC as the default application timezone.

## Authentication

- `/accounts/register/`: username/password registration using Django's `UserCreationForm`. Successful registration redirects to login with a confirmation message. No email address is collected.
- `/accounts/login/`: Django's `LoginView` and `AuthenticationForm`, with Tabler-compatible widget styling. Django validates the `next` redirect target to prevent redirects to untrusted sites. The default destination is entry history (`/entries/`); a safe `next` URL takes precedence.
- `/accounts/logout/`: Django's `LogoutView`, invoked by a CSRF-protected POST form in the navigation. GET requests do not log users out.

The built-in user model, session backend, password hashing, and password validators provide the authentication behavior. Form subclasses only add styling and password-manager autocomplete attributes. A small registration view handles user creation; it does not accept user privilege fields. Password reset and email verification are outside this demo's scope.

The landing page (`/`) introduces the application to signed-out visitors. Signed-in users visiting `/` or the registration page are redirected to their entry history. Logout returns to the public landing page. The home response is not cached because its destination depends on authentication state.

To try the workflow, start the development server, create a demo account from the home page, and log in to open History. Add a fictional entry, then use a second demo account to verify that entries are isolated between accounts.

## Entry workflows

| URL | Behavior |
| --- | --- |
| `/entries/` | Owner-specific history, newest recorded time first; optional date filtering and 20 entries per page |
| `/entries/new/` | GET displays the form; valid POST creates an entry owned by the authenticated user |
| `/entries/<id>/edit/` | GET displays the existing entry; valid POST updates its editable fields |
| `/entries/<id>/delete/` | GET displays confirmation; POST permanently deletes the entry |

All entry pages require login and send cache-control headers that prevent storing private page content. Edit and delete lookups filter by the authenticated owner before looking up the ID. Another user's entry and an unknown ID both return 404. Owner and creation time are excluded from the entry form; the create view assigns the owner on the server. Every mutation uses a CSRF-protected POST form and redirects after success.

Date/time inputs and history use the configured `DJANGO_TIME_ZONE`, displayed beside the controls. Datetime input supports seconds. Django rejects ambiguous and nonexistent local times during daylight-saving transitions.

History accepts optional `start_date` and `end_date` query parameters in `YYYY-MM-DD` format. The end date includes the entire local calendar day. Filters become UTC timestamp bounds: inclusive midnight on the start date, exclusive midnight after the end date. This respects daylight-saving changes and lets the database use the owner/time index. Invalid or reversed ranges display errors and no results. Pagination retains the filters; applying new filters starts from the first page.

The history lists severity numerically as `N/10`, escapes user content, and preserves note line breaks. Empty history and empty filtered results have distinct messages. Deletion has a separate confirmation page and a cancel link.

## Severity visualization

History includes a [Chart.js 4.5.1](https://www.chartjs.org/docs/latest/) scatter plot, loaded from a version-pinned CDN script without npm or a build step. The horizontal axis represents recorded time; the vertical axis always spans severity 1–10. Every dot is an observation, with the symptom name, time, and numeric severity in its tooltip. Different symptoms share the plot without connecting lines or aggregation. This is a display of synthetic observations, not a clinical interpretation.

The chart uses the same owner-filtered queryset and validated date range as history, independently of the current history page. It shows the latest 100 matching observations in chronological order and discloses when that limit applies. Narrow the date range to inspect older observations. History pagination remains available for every entry.

The canvas has an accessible name and description. An expandable HTML table provides the same observations and exact values; it also distinguishes observations that overlap in the plot. Without JavaScript, or if the CDN is unavailable, the table stays open and the page remains usable. The chart resizes to its container, and the table supports keyboard scrolling on narrow screens. Empty or invalid date ranges do not load the chart scripts.

Chart data adds one bounded query that loads only the fields needed for the visualization. A populated history page uses five database queries regardless of the number of plotted observations: session, authenticated user, filtered count, chart observations, and paginated history.

Django's [`json_script` filter](https://docs.djangoproject.com/en/6.1/ref/templates/builtins/#json-script) safely passes timestamps, names, and severity values to the local JavaScript file. Chart.js manages axes, positioning, responsiveness, and tooltips. A linear timestamp axis with native `Intl.DateTimeFormat` labels preserves elapsed-time spacing and the configured application timezone without a separate date adapter. No Django chart wrapper or extra Python dependency is needed.

## Entry model

`SymptomEntry` has an owner, symptom name (up to 100 characters), severity (1–10), recorded datetime, optional notes (up to 2,000 characters), and creation timestamp. Names containing only whitespace are rejected during model validation. Notes use an empty string for no content.

The recorded datetime defaults to the current time and remains editable; creation time is set once. Both use timezone-aware datetimes. Entries sort by recorded time descending, then ID descending to resolve ties. A composite owner/time/ID index supports user-specific chronological history. Deleting a user also deletes their entries.

Severity has both model validators and a database check constraint. Django does not call `full_clean()` automatically on `save()` or queryset updates: the database therefore rejects out-of-range severity even when Python validation is bypassed. Text validation belongs to model/form validation; SQLite does not enforce these text length limits. The entry `ModelForm` runs server-side validation for create and edit.

Ownership is a required relationship, not an authorization mechanism by itself. Views explicitly filter entries by the authenticated owner.

## Styling

[Tabler 1.7.0](https://docs.tabler.io/ui/getting-started/frameworks/django) supplies the page layout, navigation, cards, forms, badges, and empty states. Its Bootstrap-based stylesheet is loaded from a version-pinned jsDelivr URL with the integrity hash published in Tabler's installation guide. It replaces the standalone Bootstrap stylesheet. No Node.js installation or CSS build step is required.

The application uses Tabler's free, MIT-licensed core. Only its CSS is needed: navigation stays visible on mobile, confirmation uses a separate page, and the chart data uses native HTML details. There are no dropdowns or modals requiring Tabler JavaScript. Chart.js remains responsible for the severity visualization.

The landing page also loads Tabler's version-pinned marketing stylesheet for its hero layout. A clearly labeled static journal preview and feature cards introduce the main workflow; the preview does not query or display any account's entries.

The app uses six original [Tabler Icons](https://github.com/tabler/tabler-icons/tree/main/icons/outline). Five journal action icons are stored as inline SVG template includes under `templates/includes/icons/`. Their geometry is copied unchanged from the upstream SVG files; only the `icon` class and decorative accessibility attributes are added. They inherit the surrounding text color. Journal actions retain visible labels; the compact mobile logout control has an accessible label. No icon font, package installation, or additional network request is needed. Attribution and the MIT license are included in `licenses/tabler-icons.txt`.

`static/favicon.svg` contains the original notebook geometry with a blue rounded-square background and white strokes. The browser tab and navigation header share this local static asset. Signed-out account actions appear on the landing page and account pages; the navbar shows account details and logout only when signed in. The header stays on one row, truncates long usernames, and uses an icon-only logout button on phones. The footer links to the developer's GitHub profile, while the landing-page project description explains the CareAcross application context.

The browser needs an internet connection to load Tabler. If the CDN is unavailable, forms and journal workflows remain usable but lose the theme styling. Tabler can be self-hosted through Django static files later if offline operation becomes a requirement.

[Source Sans 3](https://fonts.google.com/specimen/Source+Sans+3) is loaded from Google Fonts in weights 400, 500, 600, and 700. Tabler's shared font variables apply it throughout the interface. `display=swap` keeps text visible while the font loads, and system fonts provide a fallback if Google Fonts is unavailable.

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
