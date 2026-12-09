"""Render app-specific deployment files without changing installed services."""
import argparse
from pathlib import Path, PurePosixPath
import re

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILES = ('gunicorn.conf.py', 'prc_law.service', 'prc_law.env.example',
                'nginx-proxy.conf', 'nginx-http.conf', 'nginx.conf')


def render(app_dir, user, group, port, output, force=False):
    if (not re.fullmatch(r'/[A-Za-z0-9_./-]+', app_dir)
            or '..' in PurePosixPath(app_dir).parts
            or len(PurePosixPath(app_dir).parts) < 3
            or app_dir.startswith('/root/')):
        raise ValueError('Use an absolute Linux application path without spaces, traversal or shell characters.')
    app_dir = str(PurePosixPath(app_dir))
    for account in (user, group):
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*\$?', account) or account == 'root':
            raise ValueError('Use an existing unprivileged Linux user and group, not root.')
    if not 1024 <= port <= 65535:
        raise ValueError('Use a free unprivileged TCP port between 1024 and 65535.')
    output = Path(output)
    if any((output / name).exists() for name in CONFIG_FILES) and not force:
        raise ValueError('Output files already exist; use --force to regenerate them after review.')

    rendered = {}
    for name in CONFIG_FILES:
        text = (ROOT / 'deploy' / name).read_text(encoding='utf-8')
        text = text.replace('/srv/prc_law', app_dir)
        text = text.replace('127.0.0.1:8000', f'127.0.0.1:{port}')
        text = text.replace('/var/www/letsencrypt', '/var/www/letsencrypt/prc_law')
        if name == 'prc_law.service':
            text = text.replace('User=prc_law', f'User={user}')
            text = text.replace('Group=prc_law', f'Group={group}')
            text = text.replace(f'{app_dir}/deploy/gunicorn.conf.py', '/etc/prc_law/gunicorn.conf.py')
            if app_dir.startswith('/home/'):
                text = text.replace('ProtectHome=true', 'ProtectHome=read-only')
        rendered[name] = text

    output.mkdir(parents=True, exist_ok=True)
    for name, text in rendered.items():
        (output / name).write_text(text, encoding='utf-8', newline='\n')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-dir', required=True, help='Absolute Linux checkout path, e.g. /home/deploy/websites/prc_law')
    parser.add_argument('--user', required=True, help='Existing service account')
    parser.add_argument('--group', required=True, help='Existing group allowed to read the checkout')
    parser.add_argument('--port', type=int, default=8017)
    parser.add_argument('--output', type=Path, default=ROOT / 'deploy/local')
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    try:
        output = render(args.app_dir, args.user, args.group, args.port, args.output, args.force)
    except ValueError as error:
        parser.error(str(error))
    print(f'Prepared files in {output}; no installed services or local .env files were changed.')


if __name__ == '__main__':
    main()
