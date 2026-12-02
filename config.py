import os

from dotenv import load_dotenv

load_dotenv()

# Project root -- this file's own directory -- so the default SQLite
# path always resolves to <project_root>/instance/clientflow.db
# regardless of which folder the app happens to be launched from.
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
_DEFAULT_SQLITE_PATH = os.path.join(BASE_DIR, "instance", "clientflow.db")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or (
        "sqlite:///" + _DEFAULT_SQLITE_PATH.replace(os.sep, "/")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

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
    WTF_CSRF_ENABLED = False
