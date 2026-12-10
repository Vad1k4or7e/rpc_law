from datetime import datetime, timezone
from ipaddress import ip_network
import json
import re
from unittest.mock import MagicMock
from urllib.error import URLError
from urllib.parse import parse_qs

import pytest
from itsdangerous import URLSafeTimedSerializer

from app.models import db, Enquiry
from app.submission import client_address, lookup_location


def fields(**changes):
    return dict(name='Test', phone='1234567890', consent='yes', message='A legal question', **changes)


@pytest.mark.parametrize('peer,forwarded,expected', [
    ('8.8.4.4', '1.1.1.1', '8.8.4.4'),
    ('127.0.0.1', '9.9.9.9, 1.1.1.1', '1.1.1.1'),
    ('127.0.0.1', '1.1.1.1, 10.0.0.2', '1.1.1.1'),
    ('127.0.0.1', 'invalid', '127.0.0.1'),
    ('::1', '2001:4860:4860::8888', '2001:4860:4860::8888'),
])
def test_trusted_proxy_chain(app, peer, forwarded, expected):
    app.config['TRUSTED_PROXY_NETWORKS'] = tuple(map(ip_network, ['127.0.0.1/32', '::1/128', '10.0.0.0/24']))
    with app.test_request_context(headers={'X-Forwarded-For': forwarded}, environ_base={'REMOTE_ADDR': peer}):
        assert client_address()[0] == expected


def test_no_proxy_headers_trusted_by_default(app):
    with app.test_request_context(headers={
        'X-Forwarded-For': '8.8.8.8', 'CF-Connecting-IP': '1.1.1.1'},
        environ_base={'REMOTE_ADDR': '127.0.0.1'}):
        assert client_address() == ('127.0.0.1', 'direct')


def test_context_is_saved_and_private(app):
    client = app.test_client()
    response = client.post('/contact', data=fields(), headers={
        'User-Agent': '<script>alert(1)</script>', 'Accept-Language': 'ru-RU',
        'Referer': 'https://example.com/page?private=secret#fragment'})
    assert response.status_code == 201
    assert 'submission' not in response.json
    row = db.session.scalar(db.select(Enquiry))
    info = row.submission.data
    assert info['ip'] == '127.0.0.1'
    assert info['location']['status'] == 'private_or_reserved'
    assert info['referrer'] == 'https://example.com/page'
    assert info['language'] == 'ru-RU'
    assert info['turnstile'] == 'not_configured'
    assert client.get('/api/v1/messages').status_code == 401
    result = client.get('/api/v1/messages', headers={'Authorization': 'Bearer test-api-token'})
    assert result.json['items'][0]['submission']['ip'] == '127.0.0.1'
    client.post('/admin/login', data={'username': 'admin', 'password': 'test-password'})
    page = client.get('/admin').get_data(as_text=True)
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in page
    assert '<script>alert(1)</script>' not in page


def test_spam_signals_do_not_discard_enquiries(app):
    client = app.test_client()
    data = fields()
    data['message'] = 'https://a.test https://b.test https://c.test'
    data['form_token'] = 'forged'
    for _ in range(2):
        assert client.post('/contact', data=data, headers={'User-Agent': 'python-requests/2'}).status_code == 201
    rows = list(db.session.scalars(db.select(Enquiry).order_by(Enquiry.id)))
    assert len(rows) == 2
    flags = rows[1].submission.data['spam_signals']
    assert {'many_links', 'automation_user_agent', 'invalid_form_token', 'recent_duplicate'} <= set(flags)


def test_timing_marker_and_honeypot(app, monkeypatch):
    client = app.test_client()
    page = client.get('/').get_data(as_text=True)
    token = re.search(r'name="form_token" value="([^"]+)"', page).group(1)
    serializer = URLSafeTimedSerializer(app.secret_key, salt='contact-timing')
    _, issued = serializer.loads(token, return_timestamp=True)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return issued

    monkeypatch.setattr('app.submission.datetime', Clock)
    assert client.post('/contact', data=fields(website='spam')).status_code == 400
    assert db.session.scalar(db.select(db.func.count()).select_from(Enquiry)) == 0
    assert client.post('/contact', data=fields(form_token=token)).status_code == 201
    row = db.session.scalar(db.select(Enquiry))
    assert 'fast_submission' in row.submission.data['spam_signals']


def test_local_geoip_success_and_failure(app, tmp_path, monkeypatch):
    import maxminddb
    database = tmp_path / 'city.mmdb'
    database.write_bytes(b'test')
    app.config['GEOIP_CITY_DB'] = str(database)
    reader = MagicMock()
    reader.__enter__.return_value.get.return_value = {
        'country': {'iso_code': 'RU', 'names': {'ru': 'Russia'}},
        'subdivisions': [{'names': {'en': 'Region'}}],
        'city': {'names': {'en': 'City'}}, 'location': {'accuracy_radius': 50}}
    opened = MagicMock(return_value=reader)
    monkeypatch.setattr(maxminddb, 'open_database', opened)
    with app.test_request_context():
        assert lookup_location('8.8.8.8')['city'] == 'City'
        assert lookup_location('127.0.0.1')['status'] == 'private_or_reserved'
    assert opened.call_count == 1
    opened.side_effect = maxminddb.errors.InvalidDatabaseError('corrupt')
    with app.test_request_context():
        assert lookup_location('8.8.8.8')['status'] == 'unavailable'
    assert app.test_client().post('/contact', data=fields(), environ_base={'REMOTE_ADDR': '8.8.8.8'}).status_code == 201


def test_turnstile_verification(app, monkeypatch):
    app.config.update(TURNSTILE_SITE_KEY='public-test', TURNSTILE_SECRET_KEY='private-test',
                      TURNSTILE_HOSTNAME='example.com')
    response = MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps({
        'success': True, 'action': 'contact', 'hostname': 'example.com'}).encode()
    verify = MagicMock(return_value=response)
    monkeypatch.setattr('app.turnstile.urlopen', verify)
    client = app.test_client()
    page = client.get('/').get_data(as_text=True)
    assert 'cf-turnstile' in page and 'public-test' in page and 'private-test' not in page
    assert client.post('/contact', data=fields()).status_code == 400
    assert not verify.called
    data = fields(**{'cf-turnstile-response': 'token'})
    assert client.post('/contact', data=data).status_code == 201
    sent = parse_qs(verify.call_args.args[0].data.decode())
    assert sent['remoteip'] == ['127.0.0.1']
    assert sent['secret'] == ['private-test']
    row = db.session.scalar(db.select(Enquiry))
    assert row.submission.data['turnstile'] == 'passed'
    app.config['TURNSTILE_HOSTNAME'] = ''
    before = verify.call_count
    assert client.post('/contact', data=data).status_code == 503
    assert verify.call_count == before
    app.config['TURNSTILE_HOSTNAME'] = 'право-рпк.рф'
    response.__enter__.return_value.read.return_value = json.dumps({
        'success': True, 'action': 'contact',
        'hostname': 'xn----7sbg7asdede.xn--p1ai'}).encode()
    assert client.post('/contact', data=data).status_code == 201
    app.config['TURNSTILE_HOSTNAME'] = 'example.com'
    response.__enter__.return_value.read.return_value = b'{"success":true,"hostname":"example.com","action":"login"}'
    assert client.post('/contact', data=data).status_code == 400
    response.__enter__.return_value.read.return_value = b'{"success":false}'
    assert client.post('/contact', data=data).status_code == 400
    response.__enter__.return_value.read.return_value = b'{"success":true,"hostname":"wrong.test","action":"contact"}'
    assert client.post('/contact', data=data).status_code == 400
    verify.side_effect = URLError('offline')
    assert client.post('/contact', data=data).status_code == 503
    assert db.session.scalar(db.select(db.func.count()).select_from(Enquiry)) == 2


def test_old_enquiry_and_schema_creation(app):
    row = Enquiry(app_id='regional-legal-firm', name='Old', phone='1234567890', consent_at=datetime.now(timezone.utc))
    db.session.add(row)
    db.session.commit()
    # init-db adds missing tables without changing existing records.
    assert app.test_cli_runner().invoke(args=['init-db']).exit_code == 0
    assert row.as_dict()['submission'] is None
    client = app.test_client()
    client.post('/admin/login', data={'username': 'admin', 'password': 'test-password'})
    assert client.get('/admin').status_code == 200
