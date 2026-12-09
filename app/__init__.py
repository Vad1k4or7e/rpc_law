from pathlib import Path
import click
from flask import Flask
from werkzeug.security import generate_password_hash
from .config import configure_app
from .extensions import register_extensions
from .routes import register_blueprints
from .errorhandlers import register_handlers
from .models import db, Enquiry


def create_app(test_config=None):
    app = Flask(__name__)
    configure_app(app, test_config)
    # CLI setup commands work before credentials are configured; serving fails closed.
    Path(app.instance_path).mkdir(exist_ok=True)
    register_extensions(app)
    register_blueprints(app)
    register_handlers(app)

    @app.cli.command('init-db')
    def init_db():
        """Create missing tables for local development only."""
        db.create_all()
        click.echo('Database tables created.')

    @app.cli.command('hash-password')
    @click.password_option()
    def hash_password(password):
        click.echo(generate_password_hash(password))

    @app.cli.command('retry-notifications')
    def retry_notifications():
        """Retry undelivered channels for this application. Run a single scheduler."""
        from .notifications import deliver
        query = db.select(Enquiry).where(Enquiry.app_id == app.config['APP_ID'],
            db.or_(Enquiry.telegram_sent.is_(False), Enquiry.email_sent.is_(False)))
        for enquiry in db.session.scalars(query).yield_per(100):
            deliver(enquiry)
        click.echo('Notification retry completed.')

    return app

app = create_app()