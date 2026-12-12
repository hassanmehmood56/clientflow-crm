import os

from dotenv import load_dotenv

load_dotenv()

# Project root -- this file's own directory -- so the default SQLite
# path always resolves to <project_root>/instance/clientflow.db
# regardless of which folder the app happens to be launched from.
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
_DEFAULT_SQLITE_PATH = os.path.join(BASE_DIR, "instance", "clientflow.db")
DEFAULT_SQLITE_URL = "sqlite:///" + _DEFAULT_SQLITE_PATH.replace(os.sep, "/")

# Minimum length for a production SECRET_KEY. The recommended way to
# generate one (see .env.example) produces 64 characters.
SECRET_KEY_MIN_LENGTH = 16

# Pakistan local time. Used only to decide what "today" is for due-date
# comparisons (overdue / upcoming); stored timestamps stay UTC.
DEFAULT_APP_TIMEZONE = "Asia/Karachi"


class ConfigurationError(RuntimeError):
    """Raised at startup when required configuration is missing or
    invalid, so a misconfigured deployment fails immediately with a
    clear message instead of serving 500 errors."""


def normalize_database_url(url):
    """Return the database URL in the form SQLAlchemy expects.

    Some platforms and tools still emit the legacy ``postgres://``
    scheme, which SQLAlchemy rejects; it is rewritten to
    ``postgresql://`` (which SQLAlchemy 2.1 maps to the psycopg 3
    driver). Every other URL -- SQLite included -- is returned
    unchanged apart from surrounding whitespace. Blank values become
    None so the caller can fall back to the SQLite default.
    """
    if url is None:
        return None
    url = url.strip()
    if not url:
        return None
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def resolve_database_url(env_value):
    """DATABASE_URL if set (normalised), otherwise the local SQLite file."""
    return normalize_database_url(env_value) or DEFAULT_SQLITE_URL


def engine_options_for(url):
    """SQLAlchemy engine options for the given database URL.

    Server databases (PostgreSQL) get ``pool_pre_ping`` so connections
    that a managed server closed while idle are detected and replaced
    instead of failing the next request. SQLite needs no pooling
    options, so it gets none.
    """
    if url.startswith("sqlite"):
        return {}
    return {"pool_pre_ping": True}


def validate_secret_key(value):
    """Raise ConfigurationError unless ``value`` is a usable secret key.

    The error message never includes the value (or any part of it).
    """
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(
            "SECRET_KEY is not set. Set the SECRET_KEY environment variable "
            "(locally in .env, in deployment as an App Setting or pipeline "
            "secret) before starting the application."
        )
    if len(value.strip()) < SECRET_KEY_MIN_LENGTH:
        raise ConfigurationError(
            f"SECRET_KEY is too short. Use at least {SECRET_KEY_MIN_LENGTH} "
            "random characters (see .env.example for how to generate one)."
        )


APP_ENVIRONMENTS = ("development", "production")


def resolve_app_env(value):
    """APP_ENV, lower-cased; unset or blank means "development".

    Unknown values (e.g. a typo such as "prod") are rejected rather than
    silently treated as development, which would skip production checks.
    """
    env = (value or "").strip().lower() or "development"
    if env not in APP_ENVIRONMENTS:
        raise ConfigurationError(
            f"APP_ENV must be one of {', '.join(APP_ENVIRONMENTS)} (got an unrecognised value)."
        )
    return env


def validate_database_url(app_env, configured):
    """In production, DATABASE_URL must be set explicitly.

    Without this, a production container that is missing the setting
    would silently fall back to a SQLite file inside the container and
    lose all data on the next restart or redeploy. Local development
    keeps the SQLite default. The message never includes any URL.
    """
    if app_env == "production" and not configured:
        raise ConfigurationError(
            "DATABASE_URL is not set. It is required when APP_ENV=production "
            "(set it as an App Setting or pipeline secret, e.g. "
            "postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require)."
        )


_DATABASE_URL_ENV = normalize_database_url(os.environ.get("DATABASE_URL"))
_DATABASE_URL = _DATABASE_URL_ENV or DEFAULT_SQLITE_URL


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")

    # "development" (default) or "production". The Docker image sets
    # APP_ENV=production, which makes DATABASE_URL mandatory.
    APP_ENV = os.environ.get("APP_ENV")
    # True only when DATABASE_URL was supplied (not the SQLite fallback).
    DATABASE_URL_CONFIGURED = _DATABASE_URL_ENV is not None

    SQLALCHEMY_DATABASE_URI = _DATABASE_URL
    SQLALCHEMY_ENGINE_OPTIONS = engine_options_for(_DATABASE_URL)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # IANA time zone name used to compute the local "today" for
    # due-date logic. Overridable per environment via APP_TIMEZONE.
    APP_TIMEZONE = os.environ.get("APP_TIMEZONE") or DEFAULT_APP_TIMEZONE

    # Session cookie security (authentication design review, approved
    # decision 4). HttpOnly and SameSite are always on. Secure requires
    # HTTPS, which local development does not use, so it is driven by
    # an environment variable -- off by default locally, turned on via
    # an Azure App Setting (SESSION_COOKIE_SECURE=true) once the app is
    # served over HTTPS in production.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"


class TestConfig(Config):
    """Configuration used only by the automated test suite (tests/).

    Never used for local development or production -- an in-memory
    SQLite database keeps tests fast and fully isolated from the real
    instance/clientflow.db, and CSRF is disabled only here so tests can
    submit forms directly without needing to extract a CSRF token first
    (the standard, documented way to test Flask-WTF forms).
    """

    TESTING = True
    SECRET_KEY = "test-secret-key"  # fine here: tests only, never used for real data
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    # Do not inherit PostgreSQL pool options if DATABASE_URL happens to
    # point at a server database in the developer's environment.
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
