"""
Shared Flask extension instances.

Each extension object is created once, here, with no app attached yet.
The application factory (app/__init__.py) attaches each one to the real
Flask app via its init_app() method. Creating them in their own module
(instead of inside __init__.py) avoids circular imports: models.py and
the route blueprints can import `db` or `login_manager` from here
without having to import app/__init__.py first.
"""

from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

# SQLAlchemy -- the ORM used by app/models.py (our 5-table schema,
# Task 1.5). Models will subclass db.Model once they are implemented.
db = SQLAlchemy()

# Flask-Login -- manages the logged-in user's session (FR-A1/A2/A3).
# login_view names the endpoint Flask-Login redirects to when an
# unauthenticated user hits a protected page (SEC-4). "auth.login"
# assumes an "auth" blueprint with a "login" route, which will be
# created in a later step -- this line is just configuration and does
# not require that blueprint to exist yet.
login_manager = LoginManager()
login_manager.login_view = "auth.login"
