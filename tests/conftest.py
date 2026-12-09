import pytest
from werkzeug.security import generate_password_hash
from app import create_app
from app.models import db


@pytest.fixture
def app():
    app = create_app(dict(TESTING=True, SECRET_KEY='test-secret',
        SQLALCHEMY_DATABASE_URI='sqlite://', WTF_CSRF_ENABLED=False,
        RATELIMIT_ENABLED=False, GEOIP_CITY_DB='', TRUSTED_PROXY_CIDRS='',
        TURNSTILE_SITE_KEY='', TURNSTILE_SECRET_KEY='', TURNSTILE_HOSTNAME='', DEV=False, DEBUG=False, ADMIN_USERNAME='admin',
        DEV_TEST__SMPT_KEY='', DEV_TEST_SMTP_USER='', DEV_TEST_MAIL_TO='', TEST_BOT_TOKEN='', TEST_CHAT_I='', TEST_CHAT_ID='',
        BOT_TOKEN='', CHAT_ID='', YANDEX_SMTP_KEY='', YANDEX_SMTP_USER='', YANDEX_MAIL_TO='',
        ADMIN_PASSWORD_HASH=generate_password_hash('test-password'),
        JUTAVIS_API_TOKEN='test-api-token', TELEGRAM_BOT_TOKEN='', SMTP_USERNAME=''))
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()
