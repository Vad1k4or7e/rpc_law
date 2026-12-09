"""Read-only checks of rendered pages, local assets and internal links.

Run from the project root: python tools/audit.py
Uses an isolated in-memory database; never sends notifications.
"""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app
from app.models import db


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        for name in ('href', 'src'):
            if attrs.get(name):
                self.links.append(attrs[name])


def main():
    app = create_app(dict(TESTING=True, SECRET_KEY='local-audit-only', DEV=False, DEBUG=False,
                          SQLALCHEMY_DATABASE_URI='sqlite://', RATELIMIT_ENABLED=False,
                          WTF_CSRF_ENABLED=False))
    client = app.test_client()
    problems = []
    pages = {}
    with app.app_context():
        db.create_all()
        for path in ('/', '/privacy', '/consent', '/admin/login', '/admin'):
            if path == '/admin':
                with client.session_transaction() as session:
                    session['admin'] = True
            # Rendering login must not depend on local admin credentials.
            app.config.update(ADMIN_USERNAME='audit', ADMIN_PASSWORD_HASH='audit-only')
            response = client.get(path)
            if response.status_code != 200:
                problems.append(f'{path}: HTTP {response.status_code}')
                continue
            parser = Page()
            parser.feed(response.text)
            pages[path] = parser
            duplicates = [key for key, count in Counter(parser.ids).items() if count > 1]
            if duplicates:
                problems.append(f'{path}: duplicate IDs {duplicates}')

        for path, parser in pages.items():
            for link in parser.links:
                resolved = urlsplit(urljoin('http://localhost' + path, link))
                if resolved.netloc != 'localhost':
                    continue
                if resolved.path.startswith('/static/') or resolved.path == '/favicon.ico':
                    if client.get(resolved.path).status_code != 200:
                        problems.append(f'{path}: missing asset {resolved.path}')
                elif resolved.fragment:
                    target = pages.get(resolved.path)
                    if target and unquote(resolved.fragment) not in target.ids:
                        problems.append(f'{path}: missing anchor {link}')
        db.session.remove()
        db.drop_all()

    static = ROOT / 'app/static'
    for stylesheet in (static / 'css').glob('*.css'):
        text = stylesheet.read_text(encoding='utf-8')
        if text.count('{') != text.count('}'):
            problems.append(f'{stylesheet.name}: unbalanced CSS braces')
        for link in re.findall(r'url\([\'"]?([^\)\'"\s]+)', text):
            if urlsplit(link).scheme or link.startswith('data:'):
                continue
            if not (stylesheet.parent / urlsplit(link).path).resolve().is_file():
                problems.append(f'{stylesheet.name}: missing asset {link}')

    if problems:
        print('\n'.join(problems))
        return 1
    print('Audit passed: public/admin pages, duplicate IDs, anchors, assets and CSS references.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
