# Deploy prc_law

Target: a Debian/Ubuntu Linux server, Python 3.11+, systemd, Nginx and Gunicorn. Run the following commands from an ordinary SSH account with sudo access. The application directory is `/srv/prc_law`; the service account and service are both `prc_law`.

Domain: **право-рпк.рф**. Its ASCII/IDNA form is **`xn----7sbg7asdede.xn--p1ai`**. Use that form in DNS/certificate tooling, Nginx, `SITE_URL` and integrations. No `www` alias is assumed.

The supplied HTTPS configuration enables a preview username/password prompt. This is separate from the application's `/admin/login` credentials. Remove the preview prompt when opening the public website; the admin login remains required.

## 1. Publish the Git repository

The repository is `git@github.com:Vad1k4or7e/rpc_law.git` and uses the `main` branch. For a fresh local checkout without a remote, configure it with:

```bash
git remote add origin git@github.com:Vad1k4or7e/rpc_law.git
git push -u origin main
```

For a private repository, configure your SSH account's read-only deployment key on the server before cloning. Do not put Git tokens or passwords in remote URLs. `.env`, `instance/`, local runtimes, password files, certificates, databases and backups are ignored. Review `git status --short` before every commit.

## 2. Server packages and checkout

Point the domain's A record at the server's public IPv4 address. Add AAAA only if the server has working public IPv6. Allow inbound TCP 80/443 and retain SSH access; do not expose port 8000. The server should be in Russia for the intended database placement.

```bash
sudo apt update
sudo apt install git python3 python3-venv nginx certbot apache2-utils sqlite3 curl
sudo useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin prc_law
sudo install -d -o "$USER" -g prc_law -m 2750 /srv/prc_law
git clone git@github.com:Vad1k4or7e/rpc_law.git /srv/prc_law
cd /srv/prc_law
python3 -m venv .venv
.venv/bin/python -m pip install -r deploy/requirements.txt
sudo install -d -o prc_law -g prc_law -m 700 /srv/prc_law/instance
sudo install -o prc_law -g prc_law -m 600 deploy/prc_law.env.example /srv/prc_law/.env
sudoedit /srv/prc_law/.env
```

Run the user creation and initial clone only once. The deploy account owns the checkout; the service account reads it through its group and writes only application data. If your SSH account's primary group differs from its username, the commands above still work because the shared group is explicitly `prc_law`.

Fill in these settings in `.env`:

- Generate `SECRET_KEY` with `.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"` and paste it into the file.
- Set `ADMIN_USERNAME` and generate `ADMIN_PASSWORD_HASH` using the interactive command below. Paste the whole hash, including `$` characters. Do not `source .env`; the app reads dotenv syntax directly.
- Keep `DEV=False`, `DEBUG=False`, `SESSION_COOKIE_SECURE=True` and the supplied `SITE_URL`.
- Configure owner notification credentials (`BOT_TOKEN`, `CHAT_ID`, Yandex user/app password/recipient). DEV/test credentials are not used in production.
- Keep `APP_ID=regional-legal-firm` when using the existing application's data. The folder name does not change the database application identifier.
- `TRUSTED_PROXY_CIDRS=127.0.0.1/32` applies to this direct Nginx → loopback Gunicorn setup. It does not trust arbitrary incoming proxy headers.
- Set `JUTAVIS_API_TOKEN` only when enabling the integration. An empty value keeps that API inaccessible.
- The optional form verifier's keys and hostname must match the production domain; use the hostname returned by the provider. Keep all verifier settings empty if disabled.

```bash
sudo -u prc_law .venv/bin/python -m flask --app wsgi hash-password
sudo -u prc_law .venv/bin/python -m flask --app wsgi init-db
sudo -u prc_law .venv/bin/python -m pytest -q -p no:cacheprovider
sudo -u prc_law .venv/bin/python tools/audit.py
sudo -u prc_law .venv/bin/python tools/check_deploy.py
sudo -u prc_law .venv/bin/gunicorn --check-config --config deploy/gunicorn.conf.py
```

The default is SQLite for this single-server setup. `init-db` creates missing tables; it is not a schema migration command. Keep the database in `instance/`, never in Git. If importing an existing database, stop writers, transfer a consistent SQLite backup into `instance/enquiries.sqlite`, set its owner to `prc_law:prc_law` and mode to `600`, then run `init-db` for missing tables. Preserve `APP_ID`.

The optional GeoIP database can be downloaded with `sudo -u prc_law .venv/bin/python tools/install_geoip.py`. It is not included in Git. Without it, enquiries still work and location is shown as unavailable.

## 3. Start Gunicorn with systemd

```bash
sudo install -m 644 deploy/prc_law.service /etc/systemd/system/prc_law.service
sudo systemctl daemon-reload
sudo systemctl enable --now prc_law
sudo systemctl status prc_law --no-pager
curl -f -o /dev/null -H 'Host: xn----7sbg7asdede.xn--p1ai' http://127.0.0.1:8000/
```

Gunicorn uses one process and four threads, binds only to `127.0.0.1:8000`, and sends logs to journald. The systemd unit allows writes to `instance/`; application code is read-only inside the service sandbox. The `.env` file is read by the app, not imported by systemd.

One process is deliberate: the current rate limiter uses in-memory storage. Before increasing workers or adding replicas, configure shared Redis storage and use a suitable shared production database. Notification delivery is synchronous, so the application and proxy timeouts allow for provider delays. Retry requests are not replayed by Nginx.

## 4. Obtain HTTPS before enabling the password prompt

Bootstrap HTTP first; the final HTTPS config cannot load before its certificate exists. Check for an existing Nginx site using the same domain and retain other sites on the server.

```bash
sudo install -d -m 755 /var/www/letsencrypt
sudo install -m 644 deploy/nginx-http.conf /etc/nginx/sites-available/prc_law
sudo ln -s /etc/nginx/sites-available/prc_law /etc/nginx/sites-enabled/prc_law
sudo nginx -t
sudo systemctl reload nginx
sudo certbot certonly --webroot -w /var/www/letsencrypt -d xn----7sbg7asdede.xn--p1ai
```

Certbot will ask for your email and agreement to its terms. While bootstrapping, the ACME challenge is available and other HTTP requests return 503. No plaintext HTTP password prompt is enabled. Resolve certificate validation failures before proceeding; check both A and AAAA records.

Create the preview login interactively, then install the final configuration:

```bash
sudo htpasswd -cB /etc/nginx/prc_law.htpasswd preview
sudo chown root:www-data /etc/nginx/prc_law.htpasswd
sudo chmod 640 /etc/nginx/prc_law.htpasswd
sudo install -m 644 deploy/nginx-proxy.conf /etc/nginx/snippets/prc_law-proxy.conf
sudo install -m 644 deploy/nginx.conf /etc/nginx/sites-available/prc_law
sudo nginx -t
sudo systemctl reload nginx
```

`-c` creates the password file; omit `-c` when changing a password or adding another user, otherwise existing entries are replaced. If Nginx uses a worker group other than Debian/Ubuntu's `www-data`, use that group on the password file.

In the supplied configuration, `/api/v1/messages` is an explicit exception to the Nginx password prompt because it already requires the application's Bearer token. Basic Auth and Bearer auth share the Authorization header. The API still returns 401 without its configured token. If the integration should be unavailable during preview, replace the API location's contents with `return 404;` instead. All other application pages and static files require the preview password.

Install the certificate renewal hook and check automatic renewal:

```bash
sudo install -d -m 755 /etc/letsencrypt/renewal-hooks/deploy
sudo install -m 755 deploy/renew-nginx.sh /etc/letsencrypt/renewal-hooks/deploy/prc_law-nginx
sudo systemctl enable --now certbot.timer
sudo certbot renew --dry-run
```

On distributions that install Certbot renewal through cron instead of a timer, use the installed renewal mechanism rather than a duplicate schedule. The deploy hook validates and reloads Nginx after an actual renewal.

## 5. Verify the domain

```bash
curl -I http://xn----7sbg7asdede.xn--p1ai/
curl -I https://xn----7sbg7asdede.xn--p1ai/
curl -u preview -I https://xn----7sbg7asdede.xn--p1ai/
curl -u preview https://xn----7sbg7asdede.xn--p1ai/robots.txt
```

Expected: HTTP redirects to HTTPS; HTTPS without a password returns 401 during preview; authenticated homepage returns 200. `curl -u preview` asks for the password rather than putting it in shell history. Open the site in a browser and check the form, policy/consent links, `/admin/login`, modal deletion, notification delivery, and mobile navigation. Confirm that the sitemap uses the configured domain. Form submissions in production create real enquiries and send notifications.

To make the website public, change `auth_basic "Private preview";` to `auth_basic off;` in `/etc/nginx/sites-available/prc_law`, then run `sudo nginx -t` and `sudo systemctl reload nginx`. Keep the application admin login, HTTPS and the API Bearer token. Make the same deliberate edit when reinstalling the versioned Nginx template, so a later copy does not unexpectedly re-enable preview protection.

## 6. Deploy updates from Git

Back up first. For SQLite, use its backup API instead of copying a live database file:

```bash
sudo install -d -o prc_law -g prc_law -m 700 /var/backups/prc_law
sudo -u prc_law sqlite3 /srv/prc_law/instance/enquiries.sqlite ".backup '/var/backups/prc_law/before-update.sqlite'"
cd /srv/prc_law
git status --short
git rev-parse HEAD
git pull --ff-only origin main
.venv/bin/python -m pip install -r deploy/requirements.txt
sudo -u prc_law .venv/bin/python -m pytest -q -p no:cacheprovider
sudo -u prc_law .venv/bin/python tools/audit.py
sudo -u prc_law .venv/bin/gunicorn --check-config --config deploy/gunicorn.conf.py
sudo systemctl restart prc_law
sudo systemctl status prc_law --no-pager
curl -f -o /dev/null -H 'Host: xn----7sbg7asdede.xn--p1ai' http://127.0.0.1:8000/
```

Record the previous commit printed by `git rev-parse HEAD`. Use a clean checkout; do not discard local changes to force a pull. Preserve separate dated backups for releases; the example filename holds only the latest pre-update copy. For PostgreSQL use an appropriate database backup instead. Keep backup copies of the untracked `.env` in protected storage as well.

Stop before restarting if any install or validation step fails. For schema changes, review and apply the release's migration plan before restarting; code rollback does not roll back a database schema. Do not run `git clean -fdx` on the server: it would remove the untracked environment and application data.

Service/Nginx files under `/etc` do not change on `git pull`. Review changes in `deploy/`, reinstall changed files deliberately, run `systemctl daemon-reload` for service changes and `nginx -t` before reloading Nginx. Keep the current public/preview choice and credentials.

To roll back code when the database remains compatible:

```bash
git switch --detach PREVIOUS_COMMIT_ID
.venv/bin/python -m pip install -r deploy/requirements.txt
sudo -u prc_law .venv/bin/gunicorn --check-config --config deploy/gunicorn.conf.py
sudo systemctl restart prc_law
```

After a corrected release is available, return with `git switch main` and deploy it normally. Restoring a database is a separate operator decision because it can discard enquiries received after the backup.

## Logs and notification retries

```bash
sudo journalctl -u prc_law -n 100 --no-pager
sudo tail -n 100 /var/log/nginx/error.log
sudo -u prc_law /srv/prc_law/.venv/bin/python -m flask --app /srv/prc_law/wsgi.py retry-notifications
```

Run retries from `/srv/prc_law` and with one retry process at a time. No retry timer is installed automatically. Provider authentication/network errors need to be resolved before retrying pending notifications.

Before opening the site, confirm the actual Russian database location and arrangements for any third-party processing against the published policy. The deployment files do not establish those arrangements or operator notifications.

References: [Gunicorn deployment](https://gunicorn.org/deploy/), [Gunicorn settings](https://gunicorn.org/reference/settings/), [Nginx Basic Auth](https://nginx.org/en/docs/http/ngx_http_auth_basic_module.html), [Certbot webroot and renewal](https://eff-certbot.readthedocs.io/en/stable/using.html).
