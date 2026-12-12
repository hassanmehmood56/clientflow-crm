"""
Health endpoint tests (Docker Phase 1A).

GET /health must be reachable without logging in, report 200 when the
database answers, report 503 when it does not, and never expose error
details, connection strings or configuration in its response. For
SQLite it must also never create a missing database file, and must
report 503 unless every model table exists.
"""

import os
import sqlite3

import flask_migrate
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app import create_app
from app.extensions import db
from app.routes.health import _sqlite_file_missing
from config import TestConfig, engine_options_for


def test_health_ok_without_login(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.is_json
    assert response.get_json() == {"status": "ok", "database": "ok"}
    assert response.headers["Cache-Control"] == "no-store"


def test_health_is_not_redirected_to_login(client):
    response = client.get("/health", follow_redirects=False)
    assert response.status_code == 200
    assert "/login" not in response.headers.get("Location", "")


def test_health_returns_503_when_database_file_is_unreachable(tmp_path):
    # A SQLite path inside a directory that does not exist cannot be
    # opened -- a real database failure, without any network access.
    missing = (tmp_path / "does-not-exist" / "crm.db").as_posix()

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{missing}"

    app = create_app(Cfg)
    response = app.test_client().get("/health")
    body = response.get_data(as_text=True)

    assert response.status_code == 503
    assert response.get_json() == {"status": "unavailable", "database": "unavailable"}
    assert "does-not-exist" not in body
    assert "sqlite" not in body.lower()
    assert "Error" not in body


def test_health_503_never_leaks_error_details(client, app, monkeypatch):
    secret_dsn = "postgresql://crm_user:SuperSecretPw@db.internal:5432/crm"

    def boom(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception(f"could not connect to {secret_dsn}"))

    monkeypatch.setattr(db.session, "execute", boom)
    response = client.get("/health")
    body = response.get_data(as_text=True)

    assert response.status_code == 503
    assert response.get_json() == {"status": "unavailable", "database": "unavailable"}
    assert "SuperSecretPw" not in body
    assert "db.internal" not in body
    assert "SELECT" not in body
    assert "Traceback" not in body


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_health_only_accepts_get(client, method):
    response = getattr(client, method)("/health")
    assert response.status_code == 405


# ---------------------------------------------------------------------------
# SQLite file and schema checks (Phase 1A review correction)
# ---------------------------------------------------------------------------

PROJECT_MIGRATIONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "migrations")


def _file_db_app(db_path):
    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path.as_posix()}"

    return create_app(Cfg)


def _release(app):
    """Close pooled SQLite connections so Windows can clean up tmp files."""
    with app.app_context():
        db.engine.dispose()


def _assert_unavailable_without_details(response, *forbidden):
    body = response.get_data(as_text=True)
    assert response.status_code == 503
    assert response.get_json() == {"status": "unavailable", "database": "unavailable"}
    for text_fragment in forbidden:
        assert text_fragment not in body


def test_missing_sqlite_file_returns_503_and_is_not_created(tmp_path):
    db_path = tmp_path / "absent-crm.db"
    app = _file_db_app(db_path)

    response = app.test_client().get("/health")

    _assert_unavailable_without_details(response, "absent-crm", tmp_path.as_posix(), "sqlite")
    assert not db_path.exists(), "the health check must not create a missing SQLite file"
    _release(app)


def test_existing_sqlite_file_without_any_tables_returns_503(tmp_path):
    db_path = tmp_path / "blank.db"
    sqlite3.connect(db_path).close()  # a real, empty SQLite file
    app = _file_db_app(db_path)

    response = app.test_client().get("/health")

    _assert_unavailable_without_details(response, "blank.db", "users", "contacts")
    _release(app)


def test_existing_sqlite_file_with_missing_required_tables_returns_503(tmp_path):
    db_path = tmp_path / "partial.db"
    app = _file_db_app(db_path)
    with app.app_context():
        db.metadata.tables["users"].create(db.engine)  # only one of the five tables
        db.metadata.tables["contacts"].create(db.engine)

    response = app.test_client().get("/health")

    _assert_unavailable_without_details(response, "partial.db", "leads", "deals", "activities")
    _release(app)


def test_empty_database_initialized_by_migrations_returns_200(tmp_path):
    db_path = tmp_path / "migrated.db"
    app = _file_db_app(db_path)
    with app.app_context():
        flask_migrate.upgrade(directory=PROJECT_MIGRATIONS)  # real migration history, no rows
        assert db.session.execute(text("SELECT COUNT(*) FROM users")).scalar() == 0

    response = app.test_client().get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "database": "ok"}
    _release(app)


def test_empty_database_initialized_by_create_all_returns_200(tmp_path):
    db_path = tmp_path / "created.db"
    app = _file_db_app(db_path)
    with app.app_context():
        db.create_all()

    assert app.test_client().get("/health").status_code == 200
    _release(app)


def test_in_memory_sqlite_without_schema_returns_503():
    # The `app` fixture creates the schema (see test_health_ok_without_login);
    # a bare in-memory database without it must not be reported healthy.
    app = create_app(TestConfig)
    _assert_unavailable_without_details(app.test_client().get("/health"), ":memory:")


def test_postgresql_keeps_plain_select_1_check(monkeypatch):
    """No file-existence or schema inspection for PostgreSQL: with
    SELECT 1 succeeding, the response is 200 even though no server
    exists -- any inspection would have tried to connect and failed."""
    url = "postgresql://crm_user:not-a-real-password@127.0.0.1:1/clientflow?connect_timeout=1"

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = url
        SQLALCHEMY_ENGINE_OPTIONS = engine_options_for(url)

    app = create_app(Cfg)
    executed = []
    monkeypatch.setattr(db.session, "execute", lambda stmt, *a, **k: executed.append(str(stmt)))

    response = app.test_client().get("/health")

    assert response.status_code == 200
    assert executed == ["SELECT 1"]


@pytest.mark.parametrize(
    "url, expected",
    [
        ("postgresql://u:p@db.example.com:5432/crm", False),
        ("sqlite://", False),
        ("sqlite:///:memory:", False),
        ("sqlite:///file:memdb1?mode=memory&cache=shared&uri=true", False),
    ],
)
def test_only_file_backed_sqlite_can_be_missing(url, expected):
    assert _sqlite_file_missing(make_url(url)) is expected
