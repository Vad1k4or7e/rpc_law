"""Request guards, error responses, and security headers."""
from flask import abort, jsonify, render_template, request
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException
from .extensions import db


def register_handlers(app):
    @app.before_request
    def require_configuration():
        if not app.secret_key or app.secret_key == 'replace-with-a-long-random-secret':
            abort(503)

    def error_response(error, message=None):
        code = error.code
        title, default_message = {
            400: ('Неверный запрос', 'Проверьте отправленные данные и повторите попытку.'),
            403: ('Доступ запрещён', 'У вас нет доступа к этой странице.'),
            404: ('Страница не найдена', 'Возможно, адрес изменился или страница была удалена.'),
            405: ('Метод не поддерживается', 'Это действие недоступно по указанному адресу.'),
            413: ('Запрос слишком большой', 'Уменьшите объём отправляемых данных.'),
            429: ('Слишком много запросов', 'Подождите немного и попробуйте снова.'),
            500: ('Ошибка сервера', 'Не удалось обработать запрос. Попробуйте позже.'),
            503: ('Сервис временно недоступен', 'Попробуйте зайти позже.'),
        }.get(code, ('Ошибка запроса', 'Не удалось выполнить запрос.'))
        # Preserve protocol headers such as Allow and Retry-After.
        response = error.get_response()
        if request.path == '/contact' or request.path.startswith('/api/'):
            response.data = jsonify(ok=False, error=message or default_message).get_data()
            response.content_type = 'application/json'
        else:
            response.data = render_template(
                '404.html' if code == 404 else 'error.html',
                code=code, title=title, message=message or default_message)
            response.content_type = 'text/html; charset=utf-8'
        return response

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return error_response(error, 'Сессия истекла. Обновите страницу и повторите попытку.')

    def http_error(error):
        return error_response(error)

    if not app.config['TRAP_HTTP_EXCEPTIONS']:
        app.register_error_handler(HTTPException, http_error)

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return error_response(error)

    @app.after_request
    def security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        if request.path.startswith(('/admin', '/api')):
            response.headers['Cache-Control'] = 'no-store'
        return response
