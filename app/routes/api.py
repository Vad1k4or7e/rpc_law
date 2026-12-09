"""Authenticated read-only enquiry API."""
import hmac
from flask import Blueprint, current_app, jsonify, request
from ..extensions import limiter
from ..models import db, Enquiry

bp = Blueprint('api', __name__)


@bp.get('/api/v1/messages')
@limiter.limit('60 per minute')
def messages_api():
    token = current_app.config['JUTAVIS_API_TOKEN']
    if not token or not hmac.compare_digest(request.headers.get('Authorization', '').encode('utf-8'),
                                             f'Bearer {token}'.encode('utf-8')):
        return jsonify(error='Unauthorized'), 401
    query = db.select(Enquiry)
    if request.args.get('app_id'):
        query = query.where(Enquiry.app_id == request.args['app_id'])
    pagination = db.paginate(query.order_by(Enquiry.id.desc()), per_page=50, max_per_page=100)
    return jsonify(items=[item.as_dict() for item in pagination.items],
                   page=pagination.page, pages=pagination.pages, total=pagination.total)
