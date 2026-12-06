"""Candidate screening agent (Flask)."""

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from .agente.modelos import crear_modelo
from .agente.puerto import ModeloAgente
from .config import Settings
from .extensions import db, migrate


def create_app(settings: Settings | None = None, modelo: ModeloAgente | None = None) -> Flask:
    """App factory. `modelo` allows injecting another adapter (tests use a scripted one)."""
    settings = settings or Settings()

    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = settings.database_url
    app.config["AJUSTES"] = settings
    app.config["MODELO"] = modelo or crear_modelo(settings)

    db.init_app(app)
    migrate.init_app(app, db)

    from . import models  # noqa: F401  (registers the models for Flask-Migrate)
    from .api.panel import bp as panel
    from .api.routes import bp
    from .api.vacantes import bp as vacantes
    from .cli import chat, sembrar

    app.register_blueprint(bp)
    app.register_blueprint(panel)
    app.register_blueprint(vacantes)
    app.cli.add_command(chat)
    app.cli.add_command(sembrar)

    @app.errorhandler(HTTPException)
    def error_json(e: HTTPException):
        # HTTP errors as JSON ({"error": ...}) instead of Werkzeug's HTML page.
        if e.response is not None:  # abort(make_response(...)) already carries its JSON body
            return e.response
        return jsonify(error=e.description), e.code

    return app
