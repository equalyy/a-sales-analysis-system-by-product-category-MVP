import hmac
import os
import secrets
import sqlite3
from pathlib import Path

import click
from flask import Flask, abort, render_template, request, session

from .analytics import analytics
from .catalog import catalog
from .db import close_db, get_db, initialize, load_demo
from .reports import money, number, percent


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=Path(app.instance_path) / "sales.sqlite3",
        SECRET_KEY=os.environ.get("SALES_SECRET_KEY") or secrets.token_hex(32),
        SEED_DEMO=True,
        MAX_CONTENT_LENGTH=64 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if config is not None:
        app.config.update(config)

    app.register_blueprint(analytics)
    app.register_blueprint(catalog)
    app.teardown_appcontext(close_db)
    app.add_template_filter(money)
    app.add_template_filter(number)
    app.add_template_filter(percent)

    @app.context_processor
    def provide_csrf():
        def csrf_token():
            if "_csrf" not in session:
                session["_csrf"] = secrets.token_urlsafe(32)
            return session["_csrf"]

        return {"csrf_token": csrf_token}

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            expected = session.get("_csrf")
            supplied = request.form.get("_csrf", "")
            if not expected or not hmac.compare_digest(expected.encode(), supplied.encode()):
                abort(400, description="Форма устарела. Обновите страницу и повторите действие.")

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", heading="Не удалось выполнить запрос", message=error.description), 400

    @app.errorhandler(404)
    def not_found(error):
        return render_template(
            "error.html", heading="Страница не найдена", message="Проверьте адрес или вернитесь к отчёту."
        ), 404

    @app.cli.command("seed-demo")
    def seed_demo():
        """Load the study dataset once without deleting existing data."""
        db = get_db()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                loaded = load_demo(db)
        except sqlite3.IntegrityError as exc:
            raise click.ClickException(
                "Учебные артикулы конфликтуют с существующими. База не изменена."
            ) from exc
        click.echo("Учебные данные загружены." if loaded else "Учебные данные уже были загружены.")

    with app.app_context():
        initialize()
    return app
