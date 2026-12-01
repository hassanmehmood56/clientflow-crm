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

from flask import Flask

from config import Config
from app.extensions import db, login_manager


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

    # Blueprints for auth, dashboard, contacts, leads, deals, and
    # activities are registered here once app/routes/*.py exist.

    return app
