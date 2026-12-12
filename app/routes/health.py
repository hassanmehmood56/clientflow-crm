"""
Health check endpoint for Docker HEALTHCHECK, Azure App Service health
checks and pipeline deployment verification.

GET /health
  200 {"status": "ok", "database": "ok"}            app and DB healthy
  503 {"status": "unavailable", "database": "unavailable"}   otherwise

Checks, in order:
1. File-backed SQLite only: the database file must already exist. The
   check runs *before* any connection is opened, because connecting to
   a missing SQLite file silently creates a new, empty one -- which
   would otherwise report "healthy" for an unmounted data volume.
2. Every backend: a lightweight ``SELECT 1``.
3. SQLite only (file or in-memory): every table defined by the
   application's models must exist, so an empty or half-initialised
   file is reported unhealthy. PostgreSQL keeps the plain ``SELECT 1``
   check; its schema is managed by the controlled ``flask db upgrade``
   deployment step.

Deliberately minimal: no authentication (probes cannot log in), and no
version numbers, configuration, paths, hostnames or error text in the
response. The server log gets only a short reason and the exception
*class name*, so nothing sensitive (such as a connection string) can
leak through it.
"""

import os

from flask import Blueprint, current_app, jsonify
from sqlalchemy import inspect, text

from app.extensions import db

health_bp = Blueprint("health", __name__)


def _is_sqlite(url):
    return url.get_backend_name() == "sqlite"


def _sqlite_file_missing(url):
    """True only for a file-backed SQLite URL whose file does not exist.

    In-memory databases (``sqlite://`` / ``sqlite:///:memory:``) and
    SQLite URI-style names (``file:...``) are never treated as missing.
    """
    if not _is_sqlite(url):
        return False
    database = url.database
    if not database or database == ":memory:" or database.startswith("file:"):
        return False
    return not os.path.exists(database)


def _missing_required_tables():
    """Model-defined tables that are absent from the connected database."""
    required = set(db.metadata.tables)
    present = set(inspect(db.session.connection()).get_table_names())
    return required - present


def _unavailable(reason, exc=None):
    detail = f" ({type(exc).__name__})" if exc is not None else ""
    current_app.logger.warning("Health check failed: %s%s", reason, detail)
    response = jsonify(status="unavailable", database="unavailable")
    response.status_code = 503
    return response


@health_bp.route("/health", methods=["GET"])
def health():
    try:
        url = db.engine.url  # building the engine does not open a connection
        if _sqlite_file_missing(url):
            response = _unavailable("SQLite database file not found")
        else:
            db.session.execute(text("SELECT 1"))
            missing = _missing_required_tables() if _is_sqlite(url) else set()
            if missing:
                response = _unavailable(
                    f"database schema incomplete ({len(missing)} required table(s) missing)"
                )
            else:
                response = jsonify(status="ok", database="ok")
    except Exception as exc:  # any DB/driver failure means "unhealthy"
        try:
            db.session.rollback()
        except Exception:
            pass  # the connection may already be unusable
        response = _unavailable("database unavailable", exc)

    # Probes must always see the live state, never a cached answer.
    response.headers["Cache-Control"] = "no-store"
    return response
