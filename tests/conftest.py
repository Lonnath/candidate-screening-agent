"""Fixtures. Tests with a database use real PostgreSQL (`TEST_DATABASE_URL`).

PostgreSQL is required because the model uses its own types and constraints (JSONB, TSTZRANGE
and the EXCLUDE constraint that prevents double bookings). The test database is recreated at
startup and tables are emptied before each test. Without a server, those tests are skipped.
"""

import os

import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from preseleccion import create_app
from preseleccion.agente.modelos.local import ModeloLocal
from preseleccion.config import Settings
from preseleccion.extensions import db

_ENV = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
URL_PRUEBAS = os.environ.get("TEST_DATABASE_URL") or _ENV.get("TEST_DATABASE_URL")


def _preparar_base(url: str) -> None:
    """Creates the test database if it does not exist (the user needs the CREATEDB permission)."""
    destino = make_url(url)
    admin = create_engine(destino.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        existe = c.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": destino.database}
        )
        if not existe:
            c.execute(text(f'CREATE DATABASE "{destino.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def app_bd():
    if not URL_PRUEBAS:
        pytest.skip("Sin TEST_DATABASE_URL")
    try:
        _preparar_base(URL_PRUEBAS)
    except Exception as e:  # server down or missing permissions
        pytest.skip(f"PostgreSQL no disponible para pruebas: {e}")
    app = create_app(Settings(database_url=URL_PRUEBAS, modelo_lenguaje="local"), ModeloLocal())
    with app.app_context():
        db.session.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        db.session.commit()
        db.drop_all()
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def app(app_bd):
    with app_bd.app_context():
        tablas = ", ".join(t.name for t in db.metadata.sorted_tables)
        db.session.execute(text(f"TRUNCATE {tablas} RESTART IDENTITY CASCADE"))
        db.session.commit()
        from preseleccion.semilla import sembrar

        sembrar()
        yield app_bd
        db.session.remove()


@pytest.fixture
def cliente(app):
    return app.test_client()
