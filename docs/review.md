# Portfolio review

The local application is ready for portfolio review. No blocking defects were found in the reviewed workflows. Deployment remains a separate, deferred step; this review does not certify a live service or suitability for real health data.

## Evidence

| Area | Result |
| --- | --- |
| Automated workflows | All 101 Django tests passed on SQLite, including authentication, CRUD, invalid input, cross-user isolation, CSRF, safe HTTP methods, and disabled admin endpoints. |
| Admin exposure | The admin application and routes are removed. Tests confirm admin pages return 404 for anonymous visitors and authenticated superusers. |
| Authorization | List and chart queries and edit/delete lookups filter by the authenticated owner. Posted owner and privilege fields cannot change ownership or account privileges. |
| Validation and database | Form/model validation and database severity constraints cover the 1-10 bounds. Migration consistency checks passed. Text limits are enforced by Django; SQLite does not enforce column lengths. |
| Date handling | Tests cover timezone conversion, inclusive calendar-day filters, daylight-saving transitions, ambiguous/nonexistent entry times, and filter overflow. |
| Query behavior | A populated history page uses five queries independent of entry count. History is paginated at 20 entries; chart data is bounded at 100 observations. |
| Browser workflows | Login, create, invalid severity submission, edit, confirmation, and delete passed in headless Edge using an isolated SQLite database. The fourteen seeded observations were retained. |
| Responsive layout | Landing, history, and entry form were checked from 320px to 1440px. History was also checked at 375px, 390px, and 768px, including a 150-character username. No page-level horizontal overflow was observed. |
| Accessibility | Browser checks confirmed keyboard access to the skip link and valid error/help references on an invalid severity field. With JavaScript disabled, the chart table remained open with all fourteen observations. Labels, numeric severity, focus styling, and the mobile logout label were reviewed. This was not a full assistive-technology audit. |
| Configuration | Production `check --deploy --fail-level WARNING` passed. `collectstatic` succeeded, and Black passed. Environment files, local databases, caches, and generated static files are ignored; tracked configuration contains development examples only. |
| Setup | A separate source copy migrated a new SQLite database successfully using the existing Python environment. A new dependency installation in a fresh environment was not repeated. |
| Neon connectivity | The developer confirmed that the local application works with both the direct and pooled Neon connection URLs on 22 October 2026. This does not verify the Vercel runtime or replace the PostgreSQL test suite. |

The screenshots were captured from the rendered application with Tabler, Source Sans 3, and Chart.js loaded. Because this execution environment blocks outbound browser requests, the browser received the downloaded public assets at their original URLs through local request interception. Application templates and CDN URLs were unchanged; the Tabler core CSS integrity hash matched. This verifies rendering with those assets, rather than public CDN connectivity from this environment.

## Remaining release checks

An earlier test suite passed against local PostgreSQL 18.6. The current 101-test suite still needs a PostgreSQL run; the most recent local PostgreSQL connection attempt could not reach the container. Before deployment, start the disposable database and run:

```powershell
uv run --env-file .env.test-postgres manage.py test --noinput
```

Neon direct and pooled connections have been verified from local development. Vercel build/runtime behavior, persistent data across redeploys, and live HTTPS smoke checks remain to be verified. Follow [the deployment guide](deployment.md) when deployment resumes. A public deployment also needs host-level login/request rate controls; Django's built-in authentication does not supply throttling.

## Interview discussion

- **Why one app and function views?** Each workflow is small enough to follow directly from URL to form, ORM query, and template. Additional services or abstractions would add indirection without a separate responsibility.
- **Where is authorization enforced?** In the queryset before an object is retrieved, rather than only by hiding links. Another owner's ID returns the same 404 as an unknown ID.
- **Why validation at several levels?** Forms provide useful feedback, model validators support non-form callers, and the severity database constraint protects writes that bypass Python validation. `save()` does not automatically call `full_clean()`.
- **Why timestamp range comparisons?** Local calendar boundaries are converted to aware timestamps, with an exclusive next-day upper bound. This includes the whole selected end day and retains an index-friendly query.
- **Why a scatter chart?** Each entry is an observation, potentially of a different symptom. Connecting those observations could imply a continuous trend that the data does not establish. The table preserves exact values and overlapping points.
- **What changes when deployed?** PostgreSQL persists entries and sessions outside the serverless filesystem. Environment settings supply secrets, HTTPS behavior, hosts, and TLS database access. Migrations run deliberately as a release step.

The deliberate limits are a shared application timezone, no password-reset email flow, CDN styling, and no clinical functionality. These are scope decisions for a small synthetic-data demonstration.
