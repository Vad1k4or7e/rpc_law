import smtplib

import pytest

from app.models import db, Enquiry
from app.notifications import deliver


def configure_destinations(app):
    app.config.update(
        TEST_BOT_TOKEN='developer-token', TEST_CHAT_I='developer-chat',
        DEV_TEST_SMTP_USER='developer@yandex.ru', DEV_TEST__SMPT_KEY='developer-key',
        DEV_TEST_MAIL_TO='developer-recipient@example.com',
        BOT_TOKEN='owner-token', CHAT_ID='owner-chat',
        YANDEX_SMTP_USER='owner@yandex.ru', YANDEX_SMTP_KEY='owner-key',
        YANDEX_MAIL_TO='owner-recipient@example.com')


def mock_providers(monkeypatch):
    sent = {'telegram': [], 'smtp': [], 'mail': []}

    async def telegram(config, text):
        sent['telegram'].append((config['TELEGRAM_BOT_TOKEN'], config['TELEGRAM_ADMIN_CHAT_ID'], text))

    class SMTP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def login(self, username, password): sent['smtp'].append((username, password))
        def send_message(self, message):
            sent['mail'].append(message)
            return {}

    monkeypatch.setattr('app.notifications.send_telegram', telegram)
    monkeypatch.setattr('app.notifications.smtplib.SMTP_SSL', SMTP)
    return sent


def submit(app):
    return app.test_client().post('/contact', data={
        'name': 'Sender', 'phone': '1234567890', 'message': 'Question', 'consent': 'yes'})


@pytest.mark.parametrize('developer', [True, False])
def test_routes_notifications_to_correct_recipient(app, monkeypatch, developer):
    configure_destinations(app)
    app.config['DEV'] = developer
    sent = mock_providers(monkeypatch)
    response = submit(app)
    assert response.status_code == 201
    assert set(response.json) == {'message'}
    target = 'developer' if developer else 'owner'
    assert sent['telegram'][0][:2] == (target + '-token', target + '-chat')
    assert sent['smtp'] == [(target + '@yandex.ru', target + '-key')]
    assert sent['mail'][0]['To'] == target + '-recipient@example.com'
    assert sent['mail'][0]['From'] == target + '@yandex.ru'
    assert ('[DEV]' in sent['mail'][0]['Subject']) is developer
    row = db.session.scalar(db.select(Enquiry))
    assert row.submission.data['notification_target'] == target
    assert row.telegram_sent and row.email_sent
    deliver(row)
    assert len(sent['mail']) == len(sent['telegram']) == 1


def test_dev_does_not_fall_back_to_owner(app, monkeypatch):
    configure_destinations(app)
    app.config.update(DEV=True, TEST_BOT_TOKEN='', DEV_TEST__SMPT_KEY='')
    sent = mock_providers(monkeypatch)
    response = submit(app)
    assert response.status_code == 201
    assert set(response.json) == {'message'}
    assert not any(sent.values())
    assert db.session.scalar(db.select(db.func.count()).select_from(Enquiry)) == 1


def test_partial_failure_retries_original_target(app, monkeypatch):
    configure_destinations(app)
    app.config['DEV'] = True
    sent = mock_providers(monkeypatch)

    async def fail(config, text):
        raise RuntimeError('private provider response and secret')

    monkeypatch.setattr('app.notifications.send_telegram', fail)
    response = submit(app)
    assert response.status_code == 201
    assert set(response.json) == {'message'}
    assert 'private provider' not in response.get_data(as_text=True)
    row = db.session.scalar(db.select(Enquiry))
    assert row.email_sent and not row.telegram_sent
    app.config['DEV'] = False

    async def recover(config, text):
        sent['telegram'].append(config['TELEGRAM_BOT_TOKEN'])

    monkeypatch.setattr('app.notifications.send_telegram', recover)
    assert deliver(row)['telegram']['status'] == 'sent'
    assert sent['telegram'] == ['developer-token']
    assert len(sent['mail']) == 1
    assert row.email_sent and row.telegram_sent


def test_smtp_auth_error_is_safe_and_other_channel_succeeds(app, monkeypatch):
    configure_destinations(app)
    mock_providers(monkeypatch)

    def fail(*args):
        raise smtplib.SMTPAuthenticationError(535, b'private account and secret-key')

    monkeypatch.setattr('app.notifications.send_email', fail)
    response = submit(app)
    assert response.status_code == 201
    assert set(response.json) == {'message'}
    assert 'secret-key' not in response.get_data(as_text=True)
    row = db.session.scalar(db.select(Enquiry))
    assert row.telegram_sent and not row.email_sent
