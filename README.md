# prc_law

Deployment to **право-рпк.рф** uses a separate Gunicorn service behind the server's existing Nginx, with an optional preview login. Follow the [shared-server deployment guide](deploy/README.md) for a checkout under your existing `websites/prc_law`, its own virtual environment and a free localhost port. `tools/prepare_deploy.py` generates matching configs for your actual path, account and port; no changes to other apps are required.

Flask application based on the supplied Russian HTML. Development identifiers and documentation are English; public pages and administration are Russian.

The homepage extends `app/templates/base.html`, which includes shared header/footer partials and `index/meta.html`. `index/index.html` assembles nine section templates: `hero`, `problems`, `services`, `about`, `management`, `subscription`, `process`, `contacts`, and `request`. Each section has a matching HTML ID. `index/services.html` contains all service cards directly. Section templates are included on the homepage; enquiry buttons select the corresponding form topic.

## Local setup (WSL Debian, Python 3.11+)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -m flask --app wsgi hash-password
```

Set `SECRET_KEY` to the generated secret, and `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH` in `.env`. Passwords are never stored in plain text. Run:

```bash
python -m flask --app wsgi init-db
python -m flask --app wsgi run
```

Open `http://127.0.0.1:5000/` or `/admin`. `init-db` creates missing tables; it does not modify existing tables. For schema changes, use Flask-Migrate (`flask --app wsgi db init`, `db migrate`, review the migration, then `db upgrade`). Designate one repository as migration owner when sharing a database.

For development, `export DEV=True DEBUG=True` is supported; exported values override `.env`. When `DEV=True`, `/admin/login` accepts `ADMIN_EMAIL` and the password matching `ADMIN_PASSWORD_HASH`. Email matching ignores surrounding whitespace and letter case. There is no separate development password or authentication bypass, and CSRF protection stays enabled. With `DEV=False`, login uses `ADMIN_USERNAME` and the same password hash; `DEBUG=True` alone does not enable email login. `ADMIN_EMAIL` is also the notification recipient, so use the intended administrator address. Missing required credentials return 503.

For local traceback debugging, run `DEV=True DEBUG=True python wsgi.py` in WSL and open `http://localhost:5000`. This entry point explicitly enables Werkzeug's interactive exception debugger only when both flags are true. It trusts localhost and 127.0.0.1, retains PIN protection, and disables the standalone console page. DEV + DEBUG enables Flask's built-in TRAP_HTTP_EXCEPTIONS setting and leaves HTTP exceptions to Werkzeug. Outside that mode, browser errors use custom HTML pages and API errors use JSON. Werkzeug returns HTTP 500 when displaying an exception traceback, including a trapped 404. Importing `wsgi:app` into a WSGI server does not install this development middleware.

DEV mode also serves `/.well-known/appspecific/com.chrome.devtools.json` with the local workspace root and a stable project UUID, following Chrome's automatic workspace format. Windows Chrome receives a Windows drive path for projects served from WSL's `/mnt/<drive>/` directories. This route is absent outside DEV mode and its JSON is not cached. Chrome still asks for permission before connecting the workspace.


Use a Linux virtual environment inside WSL Debian. Install `python3-venv` if Debian reports that venv support is missing. `.env` and the local database are excluded from version control; configure administrator and provider credentials before use.

## Notifications

`deliver()` selects `send_developer_message()` in DEV mode and `send_owner_message()` otherwise. Both independently attempt Telegram and Yandex email. Developer mode never falls back to owner credentials.

| Mode | Telegram token / chat | Yandex user / app password / recipient |
| --- | --- | --- |
| `DEV=True` | `TEST_BOT_TOKEN`, `TEST_CHAT_ID` (or `TEST_CHAT_I`) | `DEV_TEST_SMTP_USER`, `DEV_TEST__SMPT_KEY`, `DEV_TEST_MAIL_TO` |
| `DEV=False` | `BOT_TOKEN`, `CHAT_ID` | `YANDEX_SMTP_USER`, `YANDEX_SMTP_KEY`, `YANDEX_MAIL_TO` |

Names match the supplied configuration exactly, including `DEV_TEST__SMPT_KEY` and `TEST_CHAT_I`. `.env.example` lists the settings without credentials. Use Yandex mail app passwords, not the account's main password. SMTP defaults to `smtp.yandex.ru:465` with verified TLS. Developer emails come from the developer SMTP user and are marked `[DEV]`. Owner mode still supports the older Telegram/SMTP variable names when the corresponding new names are empty. `ADMIN_EMAIL` continues to control DEV admin login; `YANDEX_MAIL_TO` controls the owner notification recipient.

Enquiries are saved before delivery. HTTP 201 and a single public `message` confirm acceptance, even if notification delivery fails. The form displays only that message in green and clears the saved form. Validation and request failures display a plain error message in red. Delivery channels, destinations, and provider errors are private; delivery flags remain available in administration and failures are logged on the server.

Both channels are attempted independently; successful channels are not sent again on retry. Each new enquiry retains its original developer/owner destination for retries, even after the DEV setting changes. Existing enquiries without a recorded destination follow the current mode. Failed channels remain pending. Retry from a single worker with:

```bash
python -m flask --app wsgi retry-notifications
```

Delivery is at least once: a process crash after a provider accepts a message can cause a duplicate on retry. Retries are manual/scheduled, not a background thread. Initial delivery is synchronous and can delay the form response. Run only one retry process per application.

## One database, four applications, Jutavis

Use PostgreSQL for the shared database and set the same `DATABASE_URL` in all applications:

```dotenv
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/legal_apps
APP_ID=regional-legal-firm
```

Give every application a unique `APP_ID` (maximum 80 characters). All apps must use the same `contact_enquiries` schema. The local admin and retry command filter by `APP_ID`. This is application-level separation, not database row-level security; database credentials can access all rows. Prefer distinct least-privilege database roles for production. SQLite is only the local development default.

Configure a long random `JUTAVIS_API_TOKEN` in this service. Jutavis can read messages across apps using `GET /api/v1/messages` with `Authorization: Bearer <token>`. Optional `app_id`, `page`, and `per_page` query parameters filter/paginate results (maximum 100 per page). This endpoint is intentionally read-only. Keep the token on the Jutavis backend; never expose it to browsers. The API is ready here; connecting it inside the separate Jutavis application still requires changes in that project.

## Production and validation

```bash
python -m pytest -q
python tools/audit.py
# Linux production environment:
python -m pip install -r deploy/requirements.txt
# After generating local deployment files as described in deploy/README.md:
gunicorn --config deploy/local/gunicorn.conf.py
```

Use an HTTPS reverse proxy and set `SESSION_COOKIE_SECURE=true`. Do not enable Flask debug in production. Rate limiting uses the direct client address; behind a proxy configure trusted proxy handling for the deployment before relying on per-user limits. For multiple web processes install the Redis limiter extra (`pip install "Flask-Limiter[redis]"`) and set `RATELIMIT_STORAGE_URI=redis://...`.

The privacy policy is served at `/privacy`, with links from the form and footer. There are no media upload endpoints; `app/static/media/` contains the images used by the public site.

Provider references: [aiogram Bot](https://docs.aiogram.dev/en/latest/api/bot.html), [Yandex SMTP setup](https://yandex.ru/support/yandex-360/customers/mail/ru/mail-clients/others).


## Administration and errors

Only the configured administrator can sign in at `/admin/login`; there are no public user accounts or registration routes. `/admin` (also `/admin/`) and status updates require an administrator session. Authenticated administrators visiting the login page return to the inbox. Logout uses a CSRF-protected POST to `/admin/logout`, clears the session, and redirects to admin login. GET requests cannot log anyone out. Admin sessions expire after eight hours of inactivity; admin responses are not cached. The inbox shows 10 enquiries per page. Red delete controls open a confirmation dialog; confirmed deletion uses a CSRF-protected POST and removes the enquiry and its technical context. GET cannot delete enquiries.

`app/routes/` groups route modules: `public.py` (pages/forms), `admin.py` (administrator actions), `api.py` (authenticated messages), `seo.py` (crawler endpoints), and `devtools.py` (DEV-only discovery). `app/routes/__init__.py` registers the blueprints. `create_app()` constructs the application; importing the package does not create an extra application instance. `wsgi.py` exposes `app` and `application` for WSGI servers.

`404.html` provides the missing-page content and extends `error.html`, the reusable, themed HTTP error layout. Other HTTP errors, CSRF failures, rate limits and server failures use the same layout with the correct status. API and contact-form failures return JSON. Error responses preserve protocol headers and do not expose internal exception details.

The theme follows browser changes automatically by default, without visible theme controls. Existing light/dark preferences stored in the theme cookie are still honored. The CSRF-protected `/theme` endpoint retains one-year HttpOnly, SameSite=Lax cookie persistence (Secure on HTTPS).

## Submission context and spam review

New enquiries store IP, browser/User-Agent, preferred language, a referral URL without query strings or fragments, approximate local IP location, Turnstile result, and review signals. The details appear under each enquiry in admin and in the authenticated messages API; the public submission response does not include them. Email and Telegram notifications include IP, approximate location and review signals. Existing enquiries remain readable without metadata. `python -m flask --app wsgi init-db` creates the new `contact_enquiry_submissions` table without altering existing enquiry columns.

Spam signals are explanations for manual review, not bot identification: declared automation in User-Agent, multiple links, a very fast submission, a missing/invalid signed form marker, or a repeated phone/message within ten minutes. These signals do not reject a valid enquiry. The existing honeypot and rate limit remain active. User-Agent is self-reported, an IP can be shared, and IP location does not identify a person or an exact address.

### Nginx visitor IP

The deployment is browser → Nginx → Gunicorn → Flask. Cloudflare Turnstile is a form check, not an HTTP proxy. Install the Nginx configs using [deploy/README.md](deploy/README.md); Gunicorn listens only on loopback. Set this only for the deployment where Nginx is the immediate proxy:

```dotenv
TRUSTED_PROXY_CIDRS=127.0.0.1/32,::1/128
```

Use the actual Nginx network addresses if it runs in a separate container. Forwarded IPs are ignored by default; when configured, the app walks the chain from the immediate trusted peer. Both collection and rate limiting use that same resolved IP. Incoming `CF-Connecting-IP` headers are not trusted. Nginx must overwrite `X-Forwarded-For` as shown in the example, rather than accepting an arbitrary client-supplied IP. Restart the app after changing configuration.

### Local location database

Install dependencies from `requirements.txt`. The app reads `instance/geoip-city.mmdb` by default; set `GEOIP_CITY_DB` to use another local DB-IP City Lite MMDB path. The downloaded database is stored only in the ignored instance folder. No geolocation API is called and no visitor IP is sent to a location provider. Loopback/private addresses have no city location. A missing, corrupt, or uncovered database does not prevent submission; admin shows location as unavailable.

The [DB-IP City Lite database](https://db-ip.com/db/download/ip-to-city-lite) is distributed under CC BY 4.0; attribution links are included where location results are displayed. Replace the MMDB file periodically with a current release. New submissions use the new file; historical context is kept as recorded.

### Cloudflare Turnstile

Use the existing Cloudflare widget and configure its secret locally in the ignored `.env`:

```dotenv
TURNSTILE_SITE_KEY=0x4AAAAAAGnMo5vUbdnhLI-O
TURNSTILE_SECRET_KEY=your-secret-key
TURNSTILE_HOSTNAME=xn----7sbg7asdede.xn--p1ai
```

With no keys, Turnstile is disabled. With both keys, verification starts when the visitor submits the form. The browser waits for a fresh token before posting the enquiry, and every valid form submission must pass server-side Siteverify, including the `contact` action and configured hostname. The secret never goes into HTML. A partial configuration or provider outage rejects the submission with a retry message; it does not bypass the check. Failed verification saves no enquiry and sends no notifications. The widget resets after each attempt because verification tokens are single-use. Client verification failures display a retry message and the provider error code when available. For local tests, use Cloudflare's documented test keys and the matching hostname configuration.

The hostname is mandatory when keys are configured. Unicode domain names are normalized to ASCII IDNA before comparison. Use the exact frontend hostname for each deployment; production must not allow localhost or 127.0.0.1. Never commit the secret. Validate deployment with a fresh browser token, then confirm that replaying it is rejected; mocked tests do not establish live end-to-end validation.

The privacy policy explains the technical data retained for spam protection. Technical request details remain private.

### Policy, consent and operational responsibilities

`/privacy` publishes the policy. `/consent` publishes a separate form consent; its unchecked, required checkbox does not combine acceptance with other documents. Accepted submissions record the document version in private submission metadata and the acceptance time in `consent_at`. Existing enquiries are not retroactively marked as accepting the new document. Version identifiers live in `app/legal.py`; retain prior texts and bump the version when changing them.

The documents describe purposes, data categories, legal grounds, retention/deletion, subject requests and localization obligations. They do not certify the actual deployment or supplier arrangements. Confirm the Russian database location and the processing arrangements for every external service before production. A policy cannot substitute for the operator's required notifications, contracts and internal procedures.

Retention and subject requests require operator procedures: this app does not automatically delete records after a deadline. Deleting an enquiry removes its application database record and context; it does not remove previously delivered notifications, backups or third-party copies. The operator must handle those copies and document destruction where required. Do not treat the record's closed status as proof of destruction.

Legal references checked for the document update: [Article 18.1](https://www.consultant.ru/document/cons_doc_LAW_61801/eeeebe22bf738fd65bb66b95cc278911ae2525ee/), [Article 9](https://www.consultant.ru/document/Cons_doc_LAW_61801/6c94959bc017ac80140621762d2ac59f6006b08c/), [Article 21](https://www.consultant.ru/document/cons_doc_LAW_61801/d3fe43a7c415353b17faab255bc0de92bea127da/).

## Crawler endpoints

`/robots.txt` allows public pages and excludes administration, APIs, form actions and development discovery. DEV mode disallows all crawling. Robots rules are crawler guidance; authentication still protects private endpoints. `/sitemap.xml` includes only `/` and `/privacy`.

Set `SITE_URL=https://your-production-domain` in `.env` when the domain is known, then restart. Use only the origin, without a path or trailing slash. Until it is configured, crawler URLs use the current request origin for local testing. No production domain is assumed.

## Workspace layout and maintenance

- `app/routes/`: route blueprints.
- `app/templates/` and `app/static/`: live templates and assets.
- `app/`: configuration, models, submission handling, notifications and extensions.
- `tests/`: automated application tests; discovery is configured in `pytest.ini`.
- `tools/`: reusable audit, Telegram diagnostic and GeoIP installation helpers; see `tools/README.md`.
- `deploy/`: deployment examples.
- `instance/`, `.env`, `.venv/`, `tools/python/`: local data, credentials and runtimes, excluded from version control.

Run `python tools/audit.py` for read-only page, anchor and static-asset checks and `python -m pytest -q` for application tests. The audit uses an isolated in-memory database and sends no notifications. One-time extraction scripts, installers and notification-test state are not needed for the application.
