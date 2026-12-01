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
