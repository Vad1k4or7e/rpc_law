"""Submission context and review signals, without external IP lookups."""
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit

from flask import current_app, request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from .legal import LEGAL_DOCUMENT_VERSION

SIGNAL_LABELS = {
    'missing_user_agent': 'Не указан браузер',
    'automation_user_agent': 'User-Agent заявляет автоматизацию',
    'many_links': 'Три и более ссылок в сообщении',
    'fast_submission': 'Форма отправлена быстрее двух секунд',
    'invalid_form_token': 'Недействительный маркер формы',
    'missing_form_token': 'Нет маркера формы',
    'recent_duplicate': 'Такое же обращение уже поступало за последние 10 минут',
}


def _address(value):
    try:
        parsed = ip_address(value)
        if parsed.version == 6 and parsed.ipv4_mapped:
            return parsed.ipv4_mapped
        return parsed
    except ValueError:
        return None


def client_address():
    """Walk the forwarded chain only while the immediate sender is trusted."""
    peer = _address(request.remote_addr or '')
    if peer is None:
        return '', 'unknown'
    trusted = current_app.config['TRUSTED_PROXY_NETWORKS']
    current = peer
    forwarded = request.headers.get('X-Forwarded-For', '')
    if not forwarded or len(forwarded) > 1024:
        return str(peer), 'direct'
    chain = [_address(part.strip()) for part in forwarded.split(',')]
    if any(part is None for part in chain):
        return str(peer), 'direct'
    for candidate in reversed(chain):
        if not any(current in network for network in trusted):
            break
        current = candidate
    return str(current), 'forwarded' if current != peer else 'direct'


def client_ip():
    return client_address()[0] or 'unknown'


def form_token():
    return URLSafeTimedSerializer(current_app.secret_key, salt='contact-timing').dumps('contact')


def _referrer():
    # Query strings, fragments and embedded credentials may contain secrets.
    try:
        parts = urlsplit(request.referrer or '')
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            return ''
        host = parts.hostname
        if ':' in host:
            host = '[' + host + ']'
        if parts.port:
            host += ':' + str(parts.port)
        return urlunsplit((parts.scheme, host, parts.path[:500], '', ''))[:800]
    except ValueError:
        return ''


def lookup_location(address):
    parsed = _address(address)
    if parsed is None or not parsed.is_global:
        return {'status': 'private_or_reserved'}
    path = Path(current_app.config['GEOIP_CITY_DB'])
    if not path.is_file():
        return {'status': 'database_missing'}
    try:
        import maxminddb
        with maxminddb.open_database(str(path)) as reader:
            record = reader.get(str(parsed))
        if not record:
            return {'status': 'not_found'}

        def name(part):
            names = part.get('names', {})
            return names.get('ru') or names.get('en') or ''

        subdivisions = record.get('subdivisions', [])
        return {
            'status': 'found',
            'country': name(record.get('country', {})),
            'country_code': record.get('country', {}).get('iso_code', ''),
            'region': name(subdivisions[-1]) if subdivisions else '',
            'city': name(record.get('city', {})),
            'accuracy_radius_km': record.get('location', {}).get('accuracy_radius'),
            'provider': 'DB-IP',
        }
    except (ImportError, OSError, ValueError, RuntimeError):
        current_app.logger.warning('Local GeoIP lookup unavailable; enquiry will still be saved.')
        return {'status': 'unavailable'}


def collect_context(values, turnstile_verified=False):
    from .models import db, Enquiry

    address, source = client_address()
    agent = request.headers.get('User-Agent', '')[:500]
    signals = []
    if not agent:
        signals.append('missing_user_agent')
    elif re.search(r'bot\b|crawler|spider|curl/|python-requests|headlesschrome|selenium', agent, re.I):
        signals.append('automation_user_agent')
    links = re.findall(r'https?://|www\.', values['message'], re.I)
    if len(links) >= 3:
        signals.append('many_links')
    token = request.form.get('form_token', '')
    if token:
        try:
            _, issued = URLSafeTimedSerializer(current_app.secret_key, salt='contact-timing').loads(
                token, max_age=86400, return_timestamp=True)
            if (datetime.now(timezone.utc) - issued).total_seconds() < 2:
                signals.append('fast_submission')
        except BadSignature:
            signals.append('invalid_form_token')
    else:
        signals.append('missing_form_token')
    # Repeated submissions are a review signal, not proof of a bot.
    previous = db.session.scalar(db.select(Enquiry.id).where(
        Enquiry.app_id == current_app.config['APP_ID'],
        Enquiry.phone == values['phone'], Enquiry.message == values['message'],
        Enquiry.created_at >= datetime.now(timezone.utc) - timedelta(minutes=10)).limit(1))
    if previous:
        signals.append('recent_duplicate')
    return {
        'consent': {
            'accepted': request.form.get('consent') == 'yes',
            'document': '/consent',
            'version': LEGAL_DOCUMENT_VERSION,
            'policy_version': LEGAL_DOCUMENT_VERSION,
        },
        'ip': address,
        'peer_ip': request.remote_addr or '',
        'ip_source': source,
        'user_agent': agent,
        'language': request.headers.get('Accept-Language', '')[:200],
        'referrer': _referrer(),
        'spam_signals': signals,
        'location': lookup_location(address),
        'turnstile': 'passed' if turnstile_verified else 'not_configured',
        'notification_target': 'developer' if current_app.config['DEV'] else 'owner',
    }
