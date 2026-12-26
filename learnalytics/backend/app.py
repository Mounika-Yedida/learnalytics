"""Flask application: JSON API under /api plus the built React app."""
import os
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import psycopg
from flask import Flask, g, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from . import routes_account, routes_admin, routes_content, routes_learning, site
from .common import ApiError

STATIC = Path(__file__).resolve().parent.parent / "static"


class Json(DefaultJSONProvider):
    @staticmethod
    def default(value):
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, datetime):
            return value.isoformat()
        return DefaultJSONProvider.default(value)


def create_app():
    app = Flask(__name__, static_folder=None)
    app.json = Json(app)
    production = os.environ.get("APP_ENV") == "production"
    secret = os.environ.get("SECRET_KEY")
    if production and not secret:
        raise RuntimeError("SECRET_KEY must be set in production.")
    app.config.update(
        SECRET_KEY=secret or "local-development-only",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=production,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,
    )
    if production:
        # Render and similar hosts put one proxy in front of the app.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    for module in (routes_account, routes_admin, routes_content, routes_learning, site):
        app.register_blueprint(module.bp)

    @app.before_request
    def csrf_guard():
        # Another website cannot add a custom header to a cross-site request.
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Requested-With") != "fetch":
            return jsonify(error="Request blocked."), 403

    @app.after_request
    def finish(response):
        if "db" in g:
            if response.status_code < 400:
                g.db.commit()
            else:
                g.db.rollback()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.teardown_appcontext
    def close(_error):
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    @app.errorhandler(ApiError)
    def api_error(err):
        return jsonify(error=err.message), err.status

    @app.errorhandler(psycopg.IntegrityError)
    def duplicate(_err):
        return jsonify(error="That already exists (for example the same email or course code)."), 409

    @app.errorhandler(HTTPException)
    def http_error(err):
        return jsonify(error=err.description), err.code

    @app.errorhandler(Exception)
    def unexpected(err):
        app.logger.exception(err)
        return jsonify(error="Something went wrong on the server."), 500

    @app.get("/")
    @app.get("/<path:name>")
    def frontend(name="index.html"):
        if name == "index.html":
            return site.home(STATIC)
        if name.startswith("api/"):
            return jsonify(error="Not found."), 404
        return send_from_directory(STATIC, name)

    return app
