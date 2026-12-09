"""Register public pages, administration, API and crawler endpoints."""


def register_blueprints(app):
    from .public import bp as public_bp
    from .admin import bp as admin_bp
    from .api import bp as api_bp
    from .seo import bp as seo_bp

    for blueprint in (public_bp, admin_bp, api_bp, seo_bp):
        app.register_blueprint(blueprint)
    if app.config['DEV']:
        from .devtools import bp as devtools_bp
        app.register_blueprint(devtools_bp)
