"""
Flask application factory.

create_app() builds and configures a Flask app, instead of creating one
global `app` object the moment this module is imported. That is what
lets tests spin up a fresh, isolated app (e.g. with a temporary test
database) without touching the real one, and lets the same code be
configured differently for local development, testing, and Azure --
all through config.py and environment variables, never by editing code.

The auth and main blueprints are registered here (authentication
system). The remaining CRM blueprints (dashboard, contacts, leads,
deals, activities) are added the same way once their route files exist.
"""

import os
import sqlite3

from flask import Flask
from sqlalchemy import event
from sqlalchemy.engine import Engine

from config import Config
from app.extensions import csrf, db, login_manager, migrate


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
    csrf.init_app(app)

    # Import models so SQLAlchemy/Alembic know about them -- this also
    # registers the @login_manager.user_loader callback defined next
    # to the User model.
    from app import models  # noqa: F401

    # Blueprints. Dashboard is registered here too once its route
    # file exists.
    from app.routes.activities import activities_bp
    from app.routes.auth import auth_bp
    from app.routes.contacts import contacts_bp
    from app.routes.deals import deals_bp
    from app.routes.leads import leads_bp
    from app.routes.main import main_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(contacts_bp)
    app.register_blueprint(leads_bp)
    app.register_blueprint(deals_bp)
    app.register_blueprint(activities_bp)

    # Custom CLI commands (e.g. `flask create-admin`).
    from app.cli import create_admin

    app.cli.add_command(create_admin)

    return app
