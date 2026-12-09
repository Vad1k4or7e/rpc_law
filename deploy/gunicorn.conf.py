"""Gunicorn settings for /srv/prc_law behind the local Nginx proxy."""
bind = '127.0.0.1:8000'
wsgi_app = 'wsgi:app'

# Configure shared Redis storage before increasing workers or running replicas.
workers = 1
worker_class = 'gthread'
threads = 4
timeout = 90
graceful_timeout = 90
keepalive = 5
# systemd handles this instance; do not create a management socket in $HOME.
control_socket_disable = True

# Only the local reverse proxy may declare HTTPS.
forwarded_allow_ips = '127.0.0.1'
secure_scheme_headers = {'X-FORWARDED-PROTO': 'https'}

accesslog = '-'
errorlog = '-'
loglevel = 'info'
capture_output = True
# Avoid query strings, Authorization, cookies and visitor headers in access logs.
access_log_format = '%(t)s %(m)s %(U)s %(s)s %(L)s'
