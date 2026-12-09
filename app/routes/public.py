from datetime import datetime, timezone
import re
from flask import (Blueprint, abort, current_app, jsonify, redirect,
                   render_template, request, url_for)
from ..extensions import limiter
from ..models import db, Enquiry, EnquirySubmission
from ..notifications import deliver
from ..submission import collect_context, form_token
from ..turnstile import verify_turnstile
from ..legal import LEGAL_DOCUMENT_DATE, LEGAL_DOCUMENT_VERSION

bp = Blueprint('main', __name__)


@bp.get('/favicon.ico')
def favicon():
    return current_app.send_static_file('favicons/favicon.ico')


@bp.app_context_processor
def theme_context():
    preference = request.cookies.get('theme', 'auto')
    return {'theme_preference': preference if preference in ('auto', 'light', 'dark') else 'auto'}


@bp.post('/theme')
def set_theme():
    preference = request.form.get('theme')
    if preference not in ('auto', 'light', 'dark'):
        abort(400)
    # Only redirect to known local pages; never trust an arbitrary return URL.
    destination = request.form.get('next')
    if destination not in (url_for('main.index'), url_for('admin.inbox'), url_for('admin.login')):
        destination = url_for('main.index')
    response = redirect(destination, code=303)
    response.set_cookie('theme', preference, max_age=365 * 24 * 60 * 60,
                        httponly=True, samesite='Lax', path='/',
                        secure=request.is_secure or current_app.config['SESSION_COOKIE_SECURE'])
    return response


@bp.after_app_request
def vary_theme_response(response):
    if response.mimetype == 'text/html':
        response.vary.add('Cookie')
    return response


@bp.get('/')
def index():
    return render_template('index/index.html', form_token=form_token(),
                           turnstile_site_key=current_app.config['TURNSTILE_SITE_KEY'])


@bp.get('/privacy')
def privacy():
    return render_template('privacy.html',
                           legal_date=LEGAL_DOCUMENT_DATE, legal_version=LEGAL_DOCUMENT_VERSION,
                           page_title='Политика обработки персональных данных — РПК',
                           page_description='Политика обработки персональных данных посетителей сайта Региональной правовой компании.')


@bp.get('/consent')
def consent():
    return render_template('consent.html', legal_date=LEGAL_DOCUMENT_DATE,
                           legal_version=LEGAL_DOCUMENT_VERSION,
                           page_title='Согласие на обработку персональных данных — РПК',
                           page_description='Отдельное согласие на обработку персональных данных при отправке обращения.')


@bp.post('/contact')
@limiter.limit('5 per minute; 20 per hour')
def contact():
    values = {key: request.form.get(key, '').strip() for key in
              ('name', 'company', 'phone', 'topic', 'message')}
    limits = dict(name=120, company=200, phone=40, topic=200, message=5000)
    if request.form.get('website'):
        return jsonify(ok=False, error='Не удалось отправить обращение.'), 400
    if (not values['name'] or not re.fullmatch(r'[+\d\s()\-]{7,40}', values['phone'])
            or not 7 <= len(re.sub(r'\D', '', values['phone'])) <= 15
            or request.form.get('consent') != 'yes'
            or any(len(values[key]) > limit for key, limit in limits.items())):
        return jsonify(ok=False, error='Проверьте имя, телефон, длину сообщения и согласие на обработку данных.'), 400
    verified, error = verify_turnstile()
    if error:
        message, status = error
        return jsonify(ok=False, error=message), status
    enquiry = Enquiry(**values, app_id=current_app.config['APP_ID'],
                      consent_at=datetime.now(timezone.utc),
                      submission=EnquirySubmission(data=collect_context(values, verified)))
    db.session.add(enquiry)
    db.session.commit()
    # Delivery errors do not discard an accepted enquiry.
    deliver(enquiry)
    return jsonify(message='Обращение принято. Мы свяжемся с вами.'), 201
