# Deploy prc_law alongside existing Ubuntu applications

This guide adds one application under your existing `websites/` directory. It reuses the current Ubuntu/Nginx installation and an existing unprivileged SSH account. It does not create a system user, replace global Nginx settings, remove other sites, or install packages into another app's environment.

Repository: `git@github.com:Vad1k4or7e/rpc_law.git`, branch `main`.
Domain: **право-рпк.рф**, ASCII/IDNA **`xn----7sbg7asdede.xn--p1ai`**.

## 1. Choose the app directory, account and free port

Log in as the unprivileged account that owns `websites/`. Define these variables in each new SSH session; change the directory if your `websites/` is elsewhere:

```bash
APP_DIR="$HOME/websites/prc_law"
APP_USER="$(id -un)"
APP_GROUP="$(id -gn)"
APP_PORT=8017
ss -ltn "( sport = :$APP_PORT )"
```

If the command shows a listening socket, choose another free port. **8017 is an example, not a reserved port.** Gunicorn will bind to loopback only. Do not open this port in the firewall. The generated configuration refuses to run the app as root.

Check existing tools instead of reinstalling the server stack:

```bash
command -v git python3 nginx certbot htpasswd sqlite3 curl
python3 --version
sudo nginx -t
```

Python 3.11+ and venv support are needed. If a tool is missing, install only its package through your normal server maintenance process: `git`, `python3-venv`, `certbot`, `apache2-utils` (htpasswd), `sqlite3`, or `curl`. Reuse the installed Nginx and certificate renewal setup. No blanket `apt install nginx ...` or upgrade is required by this guide.

Check whether this app's service/domain configuration already exists. If it does, inspect and update that app's files rather than adding duplicate sites:

```bash
systemctl status prc_law --no-pager
sudo nginx -T 2>/dev/null | grep -n 'xn----7sbg7asdede.xn--p1ai'
```

Leave the existing default site, other application services and their ports alone. The only shared action later is a validated Nginx reload.

## 2. Clone into websites/ and generate matching configs

Your SSH account needs access to the GitHub repository, preferably with a read-only deploy key. Do not put passwords/tokens in the clone URL. Skip the clone if this checkout already exists.

```bash
mkdir -p "$(dirname "$APP_DIR")"
git clone git@github.com:Vad1k4or7e/rpc_law.git "$APP_DIR"
cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/python -m pip install -r deploy/requirements.txt
.venv/bin/python tools/prepare_deploy.py \
    --app-dir "$APP_DIR" --user "$APP_USER" --group "$APP_GROUP" --port "$APP_PORT"
```

The generator writes to ignored `deploy/local/` only. It produces matching Gunicorn, systemd, Nginx and environment examples for your path, account and port. It never installs/reloads anything. For a checkout under `/home/`, the service allows read access to that home path while restricting application writes to its own `instance/` directory.

Review the generated files before installing them. To change path/account/port later, rerun with the new values and `--force`; it regenerates the examples but does not overwrite `.env` or installed files under `/etc`.

## 3. Configure only this app

```bash
cd "$APP_DIR"
mkdir -p instance
chmod 700 instance
test -e .env || cp deploy/local/prc_law.env.example .env
chmod 600 .env
.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"
.venv/bin/python -m flask --app wsgi hash-password
```

Edit `.env` with your preferred editor:

- Paste the generated `SECRET_KEY` and complete `ADMIN_PASSWORD_HASH`; set `ADMIN_USERNAME`.
- Keep `DEV=False`, `DEBUG=False`, `SESSION_COOKIE_SECURE=True` and the generated domain/absolute database paths.
- Keep `APP_ID=regional-legal-firm` to retain this application's identity. Its folder name does not change that identifier.
- Fill owner notification credentials. DEV/test destinations are not used in production.
- Keep `TRUSTED_PROXY_CIDRS=127.0.0.1/32` for this direct Nginx → loopback Gunicorn connection.
- Configure the API token and optional form verifier only when required. Empty API token disables API access.

Do not `source .env`: the app reads dotenv syntax, including password hashes containing `$` characters. Do not reuse another app's environment, secret key, database or virtual environment.

```bash
.venv/bin/python -m flask --app wsgi init-db
.venv/bin/python -m pytest -q
.venv/bin/python tools/audit.py
.venv/bin/python tools/check_deploy.py --directory deploy/local
.venv/bin/gunicorn --check-config --config deploy/local/gunicorn.conf.py
```

SQLite is confined to this app's `instance/`. `init-db` creates missing tables, not schema migrations. If transferring an existing database, use a consistent backup, preserve `APP_ID`, and keep the file readable/writable only by the chosen account. The optional local GeoIP database can be installed with `.venv/bin/python tools/install_geoip.py`; missing GeoIP data does not prevent enquiries.

## 4. Install a separate Gunicorn service

```bash
sudo install -d -m 755 /etc/prc_law
sudo install -m 644 deploy/local/gunicorn.conf.py /etc/prc_law/gunicorn.conf.py
sudo install -m 644 deploy/local/prc_law.service /etc/systemd/system/prc_law.service
sudo systemd-analyze verify /etc/systemd/system/prc_law.service
sudo systemctl daemon-reload
sudo systemctl enable --now prc_law
sudo systemctl status prc_law --no-pager
curl -f -o /dev/null -H 'Host: xn----7sbg7asdede.xn--p1ai' "http://127.0.0.1:$APP_PORT/"
```

This starts only `prc_law.service`. Gunicorn uses one worker with four threads because the rate limiter is currently process-local. Configure shared rate-limit storage before adding workers/replicas. The service reads this checkout's `.env` and uses `/etc/prc_law/gunicorn.conf.py`; it does not share another application's Gunicorn process or configuration.

## 5. Add only this domain to the existing Nginx

Point the domain's A record to the server. Use AAAA only with working public IPv6. Keep existing firewall rules for the other apps; this site uses the existing HTTP/HTTPS listeners.

If a valid certificate and site already exist for this domain, reuse them and adapt only that domain's server block. Otherwise bootstrap HTTP to issue a certificate. The final HTTPS config must not be installed before the certificate exists:

```bash
sudo install -d -m 755 /var/www/letsencrypt/prc_law
sudo install -m 644 deploy/local/nginx-http.conf /etc/nginx/sites-available/prc_law
sudo ln -s /etc/nginx/sites-available/prc_law /etc/nginx/sites-enabled/prc_law
sudo nginx -t
sudo systemctl reload nginx
sudo certbot certonly --webroot -w /var/www/letsencrypt/prc_law -d xn----7sbg7asdede.xn--p1ai
```

Create the symlink only if it is not already present. These files belong to this app; do not overwrite another domain's config. `certonly --webroot` obtains this certificate without rewriting your existing Nginx sites. Other HTTP requests return 503 during bootstrap; no password is sent over plaintext HTTP.

Create the optional private-preview password. Use `-cB` only for a new app-specific file; if it already exists, use `-B` to preserve its other users:

```bash
sudo htpasswd -cB /etc/nginx/prc_law.htpasswd preview
sudo chown root:www-data /etc/nginx/prc_law.htpasswd
sudo chmod 640 /etc/nginx/prc_law.htpasswd
sudo install -m 644 deploy/local/nginx-proxy.conf /etc/nginx/snippets/prc_law-proxy.conf
sudo install -m 644 deploy/local/nginx.conf /etc/nginx/sites-available/prc_law
sudo nginx -t
sudo systemctl reload nginx
```

Use your actual Nginx worker group if it differs from `www-data`. The password protects only this domain. `/api/v1/messages` is an explicit exception because it uses the app's Bearer token instead of Basic Auth; it returns 401 without that token. If the integration should be unavailable during preview, replace that location's contents with `return 404;`.

Reuse the existing certificate renewal mechanism; do not replace its timer/cron or other apps' hooks. Add this uniquely named reload hook if your existing renewal setup does not already reload Nginx:

```bash
sudo install -d -m 755 /etc/letsencrypt/renewal-hooks/deploy
sudo install -m 755 deploy/renew-nginx.sh /etc/letsencrypt/renewal-hooks/deploy/prc_law-nginx
sudo certbot renew --cert-name xn----7sbg7asdede.xn--p1ai --dry-run
```

## 6. Verify and make public

```bash
curl -I http://xn----7sbg7asdede.xn--p1ai/
curl -I https://xn----7sbg7asdede.xn--p1ai/
curl -u preview -I https://xn----7sbg7asdede.xn--p1ai/
curl -u preview https://xn----7sbg7asdede.xn--p1ai/robots.txt
```

Expected: HTTP → HTTPS; unauthenticated HTTPS → 401 during preview; authenticated homepage → 200. The password is prompted interactively. Check the form, policy/consent, `/admin/login`, mobile menu and both notification channels. Production form tests create real enquiries.

When ready, set `auth_basic off;` in this domain's server block, validate with `nginx -t`, and reload Nginx. The app's admin login and API token remain required. Preserve this public/preview choice when reinstalling a generated Nginx file.

## 7. Updates, backup and rollback for this app

Use this account and redefine `APP_DIR`/`APP_PORT` in each new shell. Back up the database before updating; keep dated backups in protected storage. The example keeps only the latest pre-update copy:

```bash
cd "$APP_DIR"
mkdir -p instance/backups
chmod 700 instance/backups
sqlite3 instance/enquiries.sqlite ".backup 'instance/backups/before-update.sqlite'"
git status --short
git rev-parse HEAD
git pull --ff-only origin main
.venv/bin/python -m pip install -r deploy/requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python tools/audit.py
sudo systemctl restart prc_law
curl -f -o /dev/null -H 'Host: xn----7sbg7asdede.xn--p1ai' "http://127.0.0.1:$APP_PORT/"
```

Keep `.env` backups separately in protected storage too. Record the previous commit. Stop if any check fails; use a clean checkout and never force away local changes. `git clean -fdx` would delete untracked local data and the virtual environment, so do not use it here. Apply reviewed migrations separately if a release changes the schema.

`git pull` does not modify `/etc`. If a release changes deployment templates, regenerate with the same path/account/port and `--force`, review, run `tools/check_deploy.py --directory deploy/local`, and install only this app's changed files. Run `systemctl daemon-reload` for service changes and `nginx -t` before reloading Nginx. Do not overwrite existing live credentials or another app's configs.

For compatible-schema code rollback: `git switch --detach PREVIOUS_COMMIT_ID`, reinstall that revision's dependencies, and restart only `prc_law`. Return to `main` when deploying a corrected release. Restoring a database is a separate decision because it can lose enquiries received since the backup.

Logs: `sudo journalctl -u prc_law -n 100 --no-pager`. Retry notifications from this checkout with `.venv/bin/python -m flask --app wsgi retry-notifications`, one retry process at a time. No automatic retry schedule is installed.

Confirm the actual Russian database location and third-party processing arrangements against the published policy before opening the site.

References: [Gunicorn deployment](https://gunicorn.org/deploy/), [Nginx Basic Auth](https://nginx.org/en/docs/http/ngx_http_auth_basic_module.html), [Certbot webroot](https://eff-certbot.readthedocs.io/en/stable/using.html).
