"""
Flask application factory.

create_app() builds and configures a Flask app, instead of creating one
global `app` object the moment this module is imported. That is what
lets tests spin up a fresh, isolated app (e.g. with a temporary test
database) without touching the real one, and lets the same code be
configured differently for local development, testing, and Azure --
all through config.py and environment variables, never by editing code.

Models, blueprints (routes), and authentication wiring are intentionally
NOT added yet -- they are introduced in later, separate steps once
app/models.py and app/routes/*.py exist.
"""

import os
import sqlite3

from flask import Flask
from sqlalchemy import event
from sqlalchemy.engine import Engine

from config import Config
from app.extensions import db, login_manager, migrate


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    """SQLite does not enforce FOREIGN KEY constraints unless this
    pragma is set on every connection -- without it, the ON DELETE
    RESTRICT / SET NULL rules on app/models.py would silently never
    fire locally, even though they work correctly on PostgreSQL.
    Found during the Task 2.x models design review (PROJECT_TRACKER.md).
    Has no effect on non-SQLite connections.
    """
    if isinstance(dbapi_connection, sqlite3.Connection):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    # Flask does not create the instance folder by itself -- make sure
    # it exists so the dev SQLite database has somewhere to be written.
    os.makedirs(app.instance_path, exist_ok=True)

    # Attach the shared extension instances (app/extensions.py) to this
    # specific app.
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)

    # Import models so SQLAlchemy/Alembic know about them -- this must
    # happen after db.init_app() but does not create any tables itself.
    # `flask db migrate` reads these model definitions to generate each
    # migration script. Currently app/models.py defines no models yet
    # (Task 1.5 models are implemented in a later step); this import
    # becomes meaningful as soon as they are added.
    from app import models  # noqa: F401

    # Blueprints for auth, dashboard, contacts, leads, deals, and
    # activities are registered here once app/routes/*.py exist.

    return app
