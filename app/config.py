"""Environment configuration, with optional test overrides."""
from datetime import timedelta
from ipaddress import ip_network
from pathlib import Path
import os
from urllib.parse import urlsplit
from dotenv import load_dotenv


def configure_app(app, test_config=None):
    load_dotenv()
    names = ('SECRET_KEY', 'ADMIN_USERNAME', 'ADMIN_PASSWORD_HASH', 'JUTAVIS_API_TOKEN',
             'TELEGRAM_BOT_TOKEN', 'TELEGRAM_ADMIN_CHAT_ID', 'SMTP_USERNAME',
             'SMTP_PASSWORD', 'MAIL_FROM', 'ADMIN_EMAIL')
    names += ('TURNSTILE_SITE_KEY', 'TURNSTILE_SECRET_KEY', 'TURNSTILE_HOSTNAME')
    names += ('DEV_TEST__SMPT_KEY', 'DEV_TEST_SMTP_USER', 'DEV_TEST_MAIL_TO',
              'TEST_BOT_TOKEN', 'TEST_CHAT_I', 'TEST_CHAT_ID', 'BOT_TOKEN', 'CHAT_ID',
              'YANDEX_SMTP_KEY', 'YANDEX_SMTP_USER', 'YANDEX_MAIL_TO')
    app.config.from_mapping({key: os.getenv(key, '') for key in names})
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL', 'sqlite:///enquiries.sqlite'),
        APP_ID=os.getenv('APP_ID', 'regional-legal-firm'),
        SITE_URL=os.getenv('SITE_URL', '').strip().rstrip('/'),
        SMTP_HOST=os.getenv('SMTP_HOST', 'smtp.yandex.ru'),
        SMTP_PORT=int(os.getenv('SMTP_PORT', '465')),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true',
        MAX_CONTENT_LENGTH=32 * 1024,
        RATELIMIT_STORAGE_URI=os.getenv('RATELIMIT_STORAGE_URI', 'memory://'),
        DEV=os.getenv('DEV', 'false').lower() == 'true',
        DEBUG=os.getenv('DEBUG', 'false').lower() == 'true',
        TRUSTED_PROXY_CIDRS=os.getenv('TRUSTED_PROXY_CIDRS', ''),
        GEOIP_CITY_DB=os.getenv('GEOIP_CITY_DB', str(Path(app.instance_path) / 'geoip-city.mmdb')),
    )
    if test_config:
        app.config.update(test_config)
    site_url = app.config['SITE_URL'].strip().rstrip('/')
    if site_url:
        parsed = urlsplit(site_url)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.username or parsed.password or parsed.path
                or parsed.query or parsed.fragment):
            raise ValueError('SITE_URL must be an absolute HTTP(S) origin, without a path or credentials.')
    app.config['SITE_URL'] = site_url
    app.config['TRUSTED_PROXY_NETWORKS'] = tuple(
        ip_network(value.strip()) for value in app.config['TRUSTED_PROXY_CIDRS'].split(',') if value.strip())
    app.config['TRAP_HTTP_EXCEPTIONS'] = bool(app.config['DEV'] and app.config['DEBUG'])
