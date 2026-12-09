import pytest
from app import create_app
from app.models import db, Enquiry


def test_template_and_submission(app):
    client = app.test_client()
    assert client.get('/').status_code == 200
    assert client.post('/contact', data={'name': 'Иван'}).status_code == 400
    response = client.post('/contact', data=dict(name='Иван', phone='+7 902 9902828',
                                               consent='yes', message='<script>test</script>'))
    assert response.status_code == 201
    assert db.session.scalar(db.select(Enquiry)).name == 'Иван'
    assert client.get('/admin/').status_code == 302
    client.post('/admin/login', data=dict(username='admin', password='test-password'))
    page = client.get('/admin/').get_data(as_text=True)
    assert '&lt;script&gt;test&lt;/script&gt;' in page
    assert client.post('/admin/messages/1/status', data={'status': 'closed'}).status_code == 303
    assert db.session.get(Enquiry, 1).status == 'closed'


def test_api_and_application_isolation(app):
    client = app.test_client()
    client.post('/contact', data=dict(name='Test', phone='1234567890', consent='yes'))
    row = db.session.scalar(db.select(Enquiry))
    row.app_id = 'another-application'
    db.session.commit()
    assert client.get('/api/v1/messages').status_code == 401
    headers = {'Authorization': 'Bearer test-api-token'}
    assert client.get('/api/v1/messages', headers=headers).json['total'] == 1
    assert client.get('/api/v1/messages?app_id=regional-legal-firm', headers=headers).json['total'] == 0
    client.post('/admin/login', data=dict(username='admin', password='test-password'))
    assert client.post('/admin/messages/1/status', data={'status': 'closed'}).status_code == 404


def test_csrf_enforced(app):
    app.config['WTF_CSRF_ENABLED'] = True
    assert app.test_client().post('/contact', data={}).status_code == 400


def test_theme_defaults_and_cookie(app):
    client = app.test_client()
    assert 'data-theme="auto"' in client.get('/').get_data(as_text=True)
    for theme in ('dark', 'light', 'auto'):
        response = client.post('/theme', data={'theme': theme, 'next': '/'})
        assert response.status_code == 303
        cookie = client.get_cookie('theme')
        assert cookie.value == theme
        assert cookie.http_only and cookie.same_site == 'Lax' and cookie.path == '/'
        assert 'Max-Age=31536000' in response.headers['Set-Cookie']
        for path in ('/', '/admin/login'):
            page = client.get(path)
            assert f'data-theme="{theme}"' in page.get_data(as_text=True)
            assert 'theme-preference' not in page.get_data(as_text=True)
            assert 'class="theme-switch"' not in page.get_data(as_text=True)
            assert 'css/theme.css' in page.get_data(as_text=True)
            assert 'Cookie' in page.vary


def test_theme_validation_and_csrf(app):
    client = app.test_client()
    assert client.post('/theme', data={'theme': 'invalid'}).status_code == 400
    client.set_cookie('theme', '<invalid>')
    assert 'data-theme="auto"' in client.get('/').get_data(as_text=True)
    response = client.post('/theme', data={'theme': 'dark', 'next': 'https://example.com'})
    assert response.location == '/'
    response = client.post('/theme', data={'theme': 'light'}, base_url='https://localhost')
    assert 'Secure' in response.headers['Set-Cookie']
    app.config['WTF_CSRF_ENABLED'] = True
    assert client.post('/theme', data={'theme': 'dark'}).status_code == 400
    import re
    page = client.get('/').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    assert client.post('/theme', data={'theme': 'dark', 'csrf_token': token}).status_code == 303


def test_independent_delivery(app, monkeypatch):
    from app.notifications import deliver
    from datetime import datetime, timezone
    app.config.update(TELEGRAM_BOT_TOKEN='configured', TELEGRAM_ADMIN_CHAT_ID='123',
                      SMTP_USERNAME='mail@yandex.ru', SMTP_PASSWORD='secret', ADMIN_EMAIL='admin@example.com')
    async def failed_telegram(*args):
        raise RuntimeError('offline')
    class SMTP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def login(self, *args): pass
        def send_message(self, message): pass
    monkeypatch.setattr('app.notifications.send_telegram', failed_telegram)
    monkeypatch.setattr('app.notifications.smtplib.SMTP_SSL', SMTP)
    row = Enquiry(app_id='regional-legal-firm', name='Test', phone='1234567890',
                  consent_at=datetime.now(timezone.utc))
    db.session.add(row)
    db.session.commit()
    deliver(row)
    assert row.email_sent and not row.telegram_sent


def test_admin_authentication_and_logout(app):
    client = app.test_client()
    for path in ('/login', '/logout', '/register'):
        assert client.get(path).status_code == 404
    assert client.get('/admin/').location == '/admin/login'
    assert client.post('/admin/messages/1/status', data={'status': 'closed'}).location == '/admin/login'
    for username in ('admin', 'администратор'):
        response = client.post('/admin/login', data={'username': username, 'password': 'wrong'})
        assert response.status_code == 200
        assert 'Неверное имя пользователя или пароль.' in response.get_data(as_text=True)
        with client.session_transaction() as state:
            assert not state.get('admin')
    app.config['ADMIN_USERNAME'] = 'администратор'
    response = client.post('/admin/login', data={'username': 'администратор', 'password': 'test-password'})
    assert response.status_code == 303 and response.location == '/admin'
    assert client.get('/admin/login').location == '/admin'
    with client.session_transaction() as state:
        assert state['admin'] is True and state.permanent
    assert client.get('/admin/logout').status_code == 405
    assert client.get('/admin/').status_code == 200
    response = client.post('/admin/logout')
    assert response.status_code == 303 and response.location == '/admin/login'
    with client.session_transaction() as state:
        assert not state.get('admin')
    assert client.get('/admin/').status_code == 302


def test_admin_disabled_without_credentials(app):
    app.config['ADMIN_PASSWORD_HASH'] = ''
    client = app.test_client()
    assert client.get('/admin/login').status_code == 503
    assert client.post('/admin/login', data={'username': 'admin', 'password': ''}).status_code == 503


def test_dev_missing_credentials_explained():
    from werkzeug.exceptions import ServiceUnavailable
    app = create_app(dict(TESTING=True, SECRET_KEY='test-secret', DEV=True, DEBUG=True,
                          RATELIMIT_ENABLED=False, ADMIN_EMAIL='', ADMIN_PASSWORD_HASH=''))
    with pytest.raises(ServiceUnavailable) as raised:
        app.test_client().get('/admin/login')
    assert 'ADMIN_EMAIL, ADMIN_PASSWORD_HASH' in raised.value.description


def test_logout_requires_csrf(app):
    client = app.test_client()
    client.post('/admin/login', data={'username': 'admin', 'password': 'test-password'})
    app.config['WTF_CSRF_ENABLED'] = True
    assert client.post('/admin/logout').status_code == 400
    assert client.get('/admin/').status_code == 200
    import re
    page = client.get('/admin/').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    assert client.post('/admin/logout', data={'csrf_token': token}).status_code == 303
    assert client.get('/admin/').status_code == 302


def test_error_pages_and_api_errors(app):
    from flask import abort

    @app.get('/test-rate-limit')
    def rate_limit():
        abort(429)

    @app.get('/test-server-error')
    def server_error():
        raise RuntimeError('private diagnostic details')

    client = app.test_client()
    client.set_cookie('theme', 'dark')
    for path in ('/missing', '/admin/missing'):
        response = client.get(path)
        page = response.get_data(as_text=True)
        assert response.status_code == 404
        assert 'Страница не найдена' in page
        assert 'data-theme="dark"' in page
        assert 'css/theme.css' in page
        assert 'css/errors.css' in page
        assert 'class="error-code" aria-hidden="true">404' in page
        assert 'href="/#services"' in page
    assert client.get('/static/css/errors.css').status_code == 200
    response = client.get('/api/v1/missing')
    assert response.status_code == 404 and response.is_json
    assert client.get('/contact').status_code == 405
    response = client.get('/admin/logout')
    assert response.status_code == 405 and 'POST' in response.headers['Allow']
    assert client.get('/test-rate-limit').status_code == 429
    app.config['PROPAGATE_EXCEPTIONS'] = False
    response = client.get('/test-server-error')
    assert response.status_code == 500
    assert 'private diagnostic details' not in response.get_data(as_text=True)
    assert 'Ошибка сервера' in response.get_data(as_text=True)


def test_login_csrf_and_russian_labels(app):
    import re
    app.config['WTF_CSRF_ENABLED'] = True
    client = app.test_client()
    credentials = {'username': 'admin', 'password': 'test-password'}
    assert client.post('/admin/login', data=credentials).status_code == 400
    page = client.get('/admin/login').get_data(as_text=True)
    assert 'Вход администратора' in page
    assert not re.search(r'\?{2,}', page)
    credentials['csrf_token'] = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    assert client.post('/admin/login', data=credentials).status_code == 303


def test_dev_email_login(app):
    app.config.update(DEV=True, DEBUG=True, ADMIN_EMAIL='Admin@Example.com', ADMIN_USERNAME='')
    client = app.test_client()
    page = client.get('/admin/login').get_data(as_text=True)
    assert 'name="email" type="email"' in page
    assert 'name="username"' not in page
    for credentials in (
        {'email': 'other@example.com', 'password': 'test-password'},
        {'email': 'admin@example.com', 'password': 'wrong'},
        {'username': 'admin@example.com', 'password': 'test-password'},
    ):
        assert client.post('/admin/login', data=credentials).status_code == 200
        assert client.get('/admin/').status_code == 302
    response = client.post('/admin/login', data={
        'email': ' ADMIN@example.com ', 'password': 'test-password'})
    assert response.status_code == 303 and response.location == '/admin'
    assert client.get('/admin/').status_code == 200
    assert client.post('/admin/logout').status_code == 303
    assert client.get('/admin/').status_code == 302
    app.config['ADMIN_EMAIL'] = ''
    assert client.get('/admin/login').status_code == 503


def test_dev_login_csrf_and_production_boundary(app):
    app.config.update(DEV=True, ADMIN_EMAIL='admin@example.com', WTF_CSRF_ENABLED=True)
    client = app.test_client()
    assert client.post('/admin/login', data={
        'email': 'admin@example.com', 'password': 'test-password'}).status_code == 400
    app.config.update(DEV=False, DEBUG=True, WTF_CSRF_ENABLED=False)
    assert 'name="username"' in client.get('/admin/login').get_data(as_text=True)
    assert client.post('/admin/login', data={
        'email': 'admin@example.com', 'password': 'test-password'}).status_code == 200
    assert client.get('/admin/').status_code == 302


def test_exported_dev_flags_override_dotenv(monkeypatch):
    from flask import Flask
    from app.config import configure_app
    monkeypatch.setenv('DEV', 'True')
    monkeypatch.setenv('DEBUG', 'True')
    configured = Flask(__name__)
    configure_app(configured)
    assert configured.config['DEV'] is True
    assert configured.config['DEBUG'] is True


@pytest.mark.parametrize('dev,debug', [(True, True), (True, False), (False, True), (False, False)])
def test_local_startup_debugger(app, dev, debug):
    import runpy
    from pathlib import Path
    from unittest.mock import patch
    from werkzeug.debug import DebuggedApplication
    from werkzeug.test import create_environ

    app = create_app(dict(app.config, DEV=dev, DEBUG=debug,
                          TESTING=False, PROPAGATE_EXCEPTIONS=None))
    assert app.config['TRAP_HTTP_EXCEPTIONS'] is (dev and debug)

    original = app.wsgi_app
    with patch('app.create_app', return_value=app), patch.object(app, 'run') as run:
        runpy.run_path(str(Path(__file__).resolve().parents[1] / 'wsgi.py'), run_name='__main__')
    enabled = dev and debug
    assert run.call_args.kwargs == {
        'host': '127.0.0.1', 'debug': enabled, 'use_debugger': False}
    if enabled:
        assert isinstance(app.wsgi_app, DebuggedApplication)
        assert app.wsgi_app.console_path is None
        assert app.wsgi_app.check_host_trust(create_environ(base_url='http://localhost:5000'))
        assert app.wsgi_app.check_host_trust(create_environ(base_url='http://127.0.0.1:5000'))
        assert not app.wsgi_app.check_host_trust(create_environ(base_url='http://untrusted.example'))
        response = app.test_client().get('/s')
        assert response.status_code == 500
        assert 'Werkzeug Debugger' in response.get_data(as_text=True)
        assert 'NotFound' in response.get_data(as_text=True)
        response = app.test_client().get('/api/v1/missing')
        assert response.status_code == 500
        assert 'Werkzeug Debugger' in response.get_data(as_text=True)
    else:
        assert app.wsgi_app == original
        assert app.test_client().get('/_debug/crash').status_code == 404
        # app.run applies this flag when starting the real server.
        app.debug = enabled
        assert app.test_client().get('/s').status_code == 404



def test_admin_entry_point(app):
    client = app.test_client()
    for path in ('/admin', '/admin/'):
        response = client.get(path)
        assert response.status_code == 302
        assert response.location == '/admin/login'
        page = client.get(path, follow_redirects=True)
        assert page.status_code == 200
        assert 'class="admin-login"' in page.get_data(as_text=True)
        assert 'name="password"' in page.get_data(as_text=True)
        assert 'no-store' in page.headers['Cache-Control']
    response = client.post('/admin/login', data={
        'username': 'admin', 'password': 'test-password'}, follow_redirects=True)
    assert response.request.path == '/admin'
    assert response.status_code == 200
    assert 'class="admin-panel"' in response.get_data(as_text=True)
    assert 'action="/admin/logout"' in response.get_data(as_text=True)
    assert client.get('/admin/').status_code == 200
    client.post('/admin/logout')
    assert client.get('/admin').location == '/admin/login'
