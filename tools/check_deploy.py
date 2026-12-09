"""Offline consistency checks; does not replace nginx -t or Gunicorn --check-config."""
from configparser import ConfigParser
import argparse
from pathlib import Path
import re
import runpy
import sys
from urllib.parse import urlsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from flask import Flask
from app.config import configure_app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=ROOT / 'deploy')
    directory = parser.parse_args().directory
    settings = runpy.run_path(str(directory / 'gunicorn.conf.py'))
    example = dotenv_values(directory / 'prc_law.env.example')
    configured = Flask(__name__)
    configure_app(configured, {'SITE_URL': example['SITE_URL']})
    domain = urlsplit(configured.config['SITE_URL']).hostname
    assert domain == '\u043f\u0440\u0430\u0432\u043e-\u0440\u043f\u043a.\u0440\u0444'.encode('idna').decode()
    assert example['DEV'].lower() == example['DEBUG'].lower() == 'false'
    assert example['SESSION_COOKIE_SECURE'].lower() == 'true'
    for name in ('SECRET_KEY', 'ADMIN_PASSWORD_HASH', 'BOT_TOKEN', 'YANDEX_SMTP_KEY', 'JUTAVIS_API_TOKEN'):
        assert not example[name], f'{name} must remain blank in the production template'

    service = ConfigParser(interpolation=None, strict=False)
    service.read(directory / 'prc_law.service')
    app_dir = service['Service']['WorkingDirectory']
    assert service['Service']['ReadWritePaths'] == f'{app_dir}/instance'
    assert example['DATABASE_URL'].startswith(f'sqlite:///{app_dir}/instance/')
    assert re.fullmatch(r'127\.0\.0\.1:\d+', settings['bind'])
    assert settings['workers'] == 1 or example['RATELIMIT_STORAGE_URI'] != 'memory://'
    assert settings['control_socket_disable'] is True
    assert settings['forwarded_allow_ips'] == '127.0.0.1'

    proxy = (directory / 'nginx-proxy.conf').read_text()
    assert f'proxy_pass http://{settings["bind"]};' in proxy
    read_timeout = int(re.search(r'proxy_read_timeout (\d+)s;', proxy)[1])
    assert read_timeout > settings['timeout']
    assert 'proxy_next_upstream off;' in proxy
    for name in ('nginx.conf', 'nginx-http.conf'):
        text = (directory / name).read_text()
        assert text.count('{') == text.count('}'), f'{name}: unbalanced braces'
        assert f'server_name {domain};' in text
    for name in ('requirements.txt', 'gunicorn.conf.py', 'nginx-proxy.conf', 'renew-nginx.sh'):
        assert (ROOT / 'deploy' / name).is_file()
    assert b'\r' not in (ROOT / 'deploy/renew-nginx.sh').read_bytes()
    print('Deployment consistency checks passed. Validate Nginx/systemd/Gunicorn on the Linux server.')


if __name__ == '__main__':
    main()
