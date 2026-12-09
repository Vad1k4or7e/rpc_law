from app import create_app

app = create_app()
application = app

if __name__ == '__main__':
    debug_enabled = bool(app.config['DEV'] and app.config['DEBUG'])
    if debug_enabled:
        from werkzeug.debug import DebuggedApplication

        # Traceback debugging only; there is no standalone console page.
        debugger = DebuggedApplication(app.wsgi_app, evalex=True, console_path=None)
        debugger.trusted_hosts = ['.localhost', '127.0.0.1']
        app.wsgi_app = debugger

    app.run(
        host='127.0.0.1',
        debug=debug_enabled,
        # The middleware above owns debugging and its host allowlist.
        use_debugger=False,
    )
