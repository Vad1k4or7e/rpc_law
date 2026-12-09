# Project tools

Run these commands from the project root with the project's Python environment.

- `python tools/audit.py`: render public/admin pages using a temporary in-memory database and check local links, images, IDs and stylesheet references. Sends no notifications.
- `python tools/check_deploy.py`: offline checks that the production domain, service paths, proxy port, timeouts and example settings agree. Run the real Nginx/Gunicorn checks on Linux as described in `deploy/README.md`.
- `python tools/prepare_deploy.py --app-dir /home/deploy/websites/prc_law --user deploy --group deploy --port 8017`: generate app-specific deployment files under ignored `deploy/local/`. Use your actual unprivileged account, absolute checkout path and a free port. Check the result with `python tools/check_deploy.py --directory deploy/local`. No installed services are modified.
- `python tools/check_telegram.py`: read-only developer bot connection/authentication check. Uses local developer credentials without printing them; sends no messages.
- `python tools/install_geoip.py`: download and validate the optional local GeoIP database. Keeps an existing database unchanged.
- `python -m pytest -q`: run application tests. Discovery is limited to `tests/`.

`tools/python/` is an ignored local Windows Python runtime, retained for this workspace. It is not application source or a deployment dependency. The WSL `.venv/` is also local and ignored. Create a normal virtual environment on deployment.

Administrative setup and retry commands remain Flask CLI commands (`init-db`, `hash-password`, `retry-notifications`); they are not one-off scripts.
