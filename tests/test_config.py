"""
Configuration tests (Docker Phase 1A -- application readiness).

Covers SECRET_KEY startup validation, the production DATABASE_URL
requirement (APP_ENV), database URL resolution and
normalisation (SQLite default, legacy postgres:// scheme), engine
options per backend, and the psycopg 3 driver mapping. Nothing here
connects to PostgreSQL: SQLAlchemy creates engines lazily, so the
driver and pool settings can be inspected without any network access.
"""

import os
import subprocess
import sys

import pytest

from app import create_app
from app.extensions import db
from config import (
    DEFAULT_SQLITE_URL,
    ConfigurationError,
    TestConfig,
    engine_options_for,
    normalize_database_url,
    resolve_app_env,
    resolve_database_url,
    validate_database_url,
    validate_secret_key,
)

VALID_KEY = "a3f1" * 16  # 64 characters, shaped like a generated key


class _ProductionLike(TestConfig):
    """Behaves like a real deployment for the SECRET_KEY check
    (TESTING off) while still using an in-memory SQLite database."""

    TESTING = False
    SECRET_KEY = None
    APP_ENV = None  # development, whatever the shell running pytest has set


# ---------------------------------------------------------------------------
# SECRET_KEY validation
# ---------------------------------------------------------------------------


def test_missing_secret_key_fails_at_startup():
    with pytest.raises(ConfigurationError, match="SECRET_KEY is not set"):
        create_app(_ProductionLike)


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_blank_secret_key_fails_at_startup(blank):
    class Cfg(_ProductionLike):
        SECRET_KEY = blank

    with pytest.raises(ConfigurationError, match="SECRET_KEY is not set"):
        create_app(Cfg)


def test_short_secret_key_fails_without_revealing_it():
    short_key = "tiny-key-42"

    class Cfg(_ProductionLike):
        SECRET_KEY = short_key

    with pytest.raises(ConfigurationError) as excinfo:
        create_app(Cfg)
    assert "too short" in str(excinfo.value)
    assert short_key not in str(excinfo.value)


def test_valid_secret_key_starts_and_serves_login():
    class Cfg(_ProductionLike):
        SECRET_KEY = VALID_KEY

    app = create_app(Cfg)
    assert app.config["SECRET_KEY"] == VALID_KEY
    assert app.test_client().get("/login").status_code == 200


def test_validate_secret_key_accepts_valid_and_rejects_none():
    validate_secret_key(VALID_KEY)  # does not raise
    with pytest.raises(ConfigurationError):
        validate_secret_key(None)


def test_test_config_is_exempt_and_keeps_working(app):
    # The shared `app` fixture is built from TestConfig.
    assert app.testing is True
    assert app.config["SECRET_KEY"] == "test-secret-key"


# ---------------------------------------------------------------------------
# Database URL resolution and normalisation
# ---------------------------------------------------------------------------


def test_sqlite_is_the_default_when_database_url_unset():
    assert resolve_database_url(None) == DEFAULT_SQLITE_URL
    assert resolve_database_url("") == DEFAULT_SQLITE_URL
    assert resolve_database_url("   ") == DEFAULT_SQLITE_URL
    assert DEFAULT_SQLITE_URL.startswith("sqlite:///")
    assert DEFAULT_SQLITE_URL.endswith("instance/clientflow.db")


def test_legacy_postgres_scheme_is_normalized():
    assert (
        normalize_database_url("postgres://user:pw@db.example.com:5432/crm?sslmode=require")
        == "postgresql://user:pw@db.example.com:5432/crm?sslmode=require"
    )


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://user:pw@db.example.com:5432/crm",
        "postgresql+psycopg://user:pw@db.example.com:5432/crm",
        "sqlite:///relative.db",
        "sqlite:///:memory:",
    ],
)
def test_other_urls_are_left_unchanged(url):
    assert normalize_database_url(url) == url
    assert normalize_database_url(f"  {url}  ") == url


def test_engine_options_sqlite_has_no_pool_options():
    assert engine_options_for("sqlite:///:memory:") == {}
    assert engine_options_for(DEFAULT_SQLITE_URL) == {}
    assert TestConfig.SQLALCHEMY_ENGINE_OPTIONS == {}


def test_engine_options_postgresql_enable_pre_ping():
    assert engine_options_for("postgresql://u:p@h:5432/d") == {"pool_pre_ping": True}


def test_postgresql_url_uses_psycopg3_with_pre_ping_without_connecting():
    url = normalize_database_url("postgres://crm_user:not-a-real-password@127.0.0.1:1/clientflow")

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = url
        SQLALCHEMY_ENGINE_OPTIONS = engine_options_for(url)

    app = create_app(Cfg)
    with app.app_context():
        engine = db.engine  # created lazily -- no connection is opened
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "psycopg"
        assert engine.pool._pre_ping is True


def test_sqlite_engine_works_in_test_config(app):
    with app.app_context():
        assert db.engine.dialect.name == "sqlite"


# ---------------------------------------------------------------------------
# Production requires DATABASE_URL (Phase 1B safety review)
# ---------------------------------------------------------------------------

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Production(_ProductionLike):
    SECRET_KEY = VALID_KEY
    APP_ENV = "production"
    DATABASE_URL_CONFIGURED = False


def test_production_without_database_url_fails_at_startup():
    with pytest.raises(ConfigurationError, match="DATABASE_URL is not set"):
        create_app(_Production)


@pytest.mark.parametrize("value", ["production", "PRODUCTION", "  Production  "])
def test_app_env_production_is_case_and_space_insensitive(value):
    class Cfg(_Production):
        APP_ENV = value

    with pytest.raises(ConfigurationError, match="DATABASE_URL is not set"):
        create_app(Cfg)


def test_production_with_database_url_starts():
    class Cfg(_Production):
        DATABASE_URL_CONFIGURED = True  # the in-memory URI stands in for it

    app = create_app(Cfg)
    assert app.test_client().get("/login").status_code == 200


@pytest.mark.parametrize("value", [None, "", "  ", "development", "Development"])
def test_development_keeps_sqlite_fallback(value):
    class Cfg(_Production):
        APP_ENV = value

    assert create_app(Cfg).test_client().get("/login").status_code == 200


def test_unknown_app_env_is_rejected_not_treated_as_development():
    class Cfg(_Production):
        APP_ENV = "prod"

    with pytest.raises(ConfigurationError, match="APP_ENV must be one of"):
        create_app(Cfg)


def test_test_config_is_exempt_from_production_database_check():
    class Cfg(TestConfig):
        APP_ENV = "production"
        DATABASE_URL_CONFIGURED = False

    assert create_app(Cfg).testing is True


def test_database_error_message_contains_no_url_or_credentials():
    with pytest.raises(ConfigurationError) as excinfo:
        validate_database_url("production", configured=False)
    message = str(excinfo.value)
    assert "USER:PASSWORD" in message  # placeholder only
    assert "sqlite" not in message and "instance" not in message


def test_resolve_app_env_and_validate_database_url_units():
    assert resolve_app_env(None) == "development"
    assert resolve_app_env(" PRODUCTION ") == "production"
    validate_database_url("development", configured=False)  # no error
    validate_database_url("production", configured=True)  # no error


def _config_in_fresh_process(env_overrides):
    """Import config.py in a clean interpreter with the given environment
    and report what it resolved -- checks the real environment wiring,
    which in-process tests cannot because config.py reads it on import."""
    env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "APP_ENV")}
    env.update(env_overrides)
    code = (
        "import config; c = config.Config; "
        "print(c.DATABASE_URL_CONFIGURED, c.SQLALCHEMY_DATABASE_URI.split(':', 1)[0], "
        "config.resolve_app_env(c.APP_ENV))"
    )
    # python-dotenv never overrides variables that are already set, and
    # the blank values below are "set", so a local .env cannot leak in.
    env.setdefault("DATABASE_URL", "")
    env.setdefault("APP_ENV", "")
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=PROJECT_ROOT, env=env,
        capture_output=True, text=True, check=True,
    )
    return out.stdout.split()


def test_environment_without_database_url_is_reported_as_not_configured():
    assert _config_in_fresh_process({}) == ["False", "sqlite", "development"]


def test_environment_with_database_url_is_reported_as_configured():
    result = _config_in_fresh_process(
        {"DATABASE_URL": "postgres://u:p@db.example.com/crm", "APP_ENV": "production"}
    )
    assert result == ["True", "postgresql", "production"]
