"""Server-side verification for the contact form's optional Turnstile widget."""
import json
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app, request
from .submission import client_ip


def verify_turnstile():
    site_key = current_app.config['TURNSTILE_SITE_KEY']
    secret = current_app.config['TURNSTILE_SECRET_KEY']
    if not site_key and not secret:
        return False, None
    if not site_key or not secret:
        return False, ('Защита формы не настроена. Свяжитесь с нами по телефону.', 503)
    token = request.form.get('cf-turnstile-response', '')
    if not token or len(token) > 2048:
        return False, ('Пройдите проверку защиты от спама.', 400)
    payload = urlencode({'secret': secret, 'response': token, 'remoteip': client_ip()}).encode()
    verification = Request('https://challenges.cloudflare.com/turnstile/v0/siteverify',
                           data=payload, headers={'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urlopen(verification, timeout=5) as response:
            result = json.loads(response.read(65536))
    except (URLError, OSError, ValueError):
        current_app.logger.warning('Turnstile verification unavailable.')
        return False, ('Проверка защиты временно недоступна. Попробуйте позже.', 503)
    if not isinstance(result, dict):
        return False, ('Проверка защиты временно недоступна. Попробуйте позже.', 503)
    if result.get('success') is not True or result.get('action') != 'contact':
        return False, ('Проверка защиты не пройдена. Повторите попытку.', 400)
    expected = current_app.config['TURNSTILE_HOSTNAME'].lower()
    if expected and result.get('hostname', '').lower() != expected:
        return False, ('Проверка защиты не пройдена. Повторите попытку.', 400)
    return True, None
