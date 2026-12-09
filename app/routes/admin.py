"""Administrator authentication and enquiry management; no public user accounts."""
from functools import wraps
import hmac
from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash
from ..extensions import limiter
from ..models import db, Enquiry
from ..submission import SIGNAL_LABELS

bp = Blueprint('admin', __name__, url_prefix='/admin')


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('admin'):
            return redirect(url_for('admin.login'))
        return view(*args, **kwargs)
    return wrapped


@bp.route('/login', methods=['GET', 'POST'])
@limiter.limit('10 per minute', methods=['POST'])
def login():
    if session.get('admin'):
        return redirect(url_for('admin.inbox'))
    config = current_app.config
    email_login = config['DEV']
    identity = config['ADMIN_EMAIL'] if email_login else config['ADMIN_USERNAME']
    if email_login:
        identity = identity.strip().casefold()
    missing = []
    if not identity:
        missing.append('ADMIN_EMAIL' if email_login else 'ADMIN_USERNAME')
    if not config['ADMIN_PASSWORD_HASH']:
        missing.append('ADMIN_PASSWORD_HASH')
    if missing:
        if config['DEV']:
            abort(503, description='Admin login is not configured. Set '
                  + ', '.join(missing) + ' in .env and restart the server.')
        abort(503)
    if request.method == 'POST':
        submitted = request.form.get('email' if email_login else 'username', '')
        if email_login:
            submitted = submitted.strip().casefold()
        if (hmac.compare_digest(submitted.encode('utf-8'), identity.encode('utf-8'))
                and check_password_hash(config['ADMIN_PASSWORD_HASH'], request.form.get('password', ''))):
            session.clear()
            session['admin'] = True
            session.permanent = True
            return redirect(url_for('admin.inbox'), code=303)
        flash('Неверный email или пароль.' if email_login else 'Неверное имя пользователя или пароль.')
    return render_template('admin/login.html', email_login=email_login)


@bp.post('/logout')
@admin_required
def logout():
    session.clear()
    return redirect(url_for('admin.login'), code=303)


@bp.get('', strict_slashes=False)
@admin_required
def inbox():
    query = db.select(Enquiry).where(Enquiry.app_id == current_app.config['APP_ID'])
    if request.args.get('status') in ('new', 'in_progress', 'closed'):
        query = query.where(Enquiry.status == request.args['status'])
    pagination = db.paginate(query.order_by(Enquiry.id.desc()), per_page=10)
    return render_template('admin/inbox.html', pagination=pagination, signal_labels=SIGNAL_LABELS)


@bp.post('/messages/<int:message_id>/status')
@admin_required
def update_status(message_id):
    enquiry = db.session.scalar(db.select(Enquiry).where(
        Enquiry.id == message_id, Enquiry.app_id == current_app.config['APP_ID']))
    if enquiry is None:
        abort(404)
    status = request.form.get('status')
    if status not in ('new', 'in_progress', 'closed'):
        abort(400)
    enquiry.status = status
    db.session.commit()
    return redirect(url_for('admin.inbox'), code=303)


@bp.post('/messages/<int:message_id>/delete')
@admin_required
def delete_message(message_id):
    enquiry = db.session.scalar(db.select(Enquiry).where(
        Enquiry.id == message_id, Enquiry.app_id == current_app.config['APP_ID']))
    if enquiry is None:
        abort(404)
    if request.form.get('confirm') != 'yes':
        abort(400)
    db.session.delete(enquiry)
    db.session.commit()
    return jsonify(ok=True)
