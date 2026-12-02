"""
Shared pytest fixtures for the authentication test suite.

`app` builds a fresh Flask app configured with TestConfig (in-memory
SQLite, CSRF disabled) for every test function, so tests never touch
the real instance/clientflow.db and never affect each other.
"""

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Contact, User
from config import TestConfig

TEST_USER_EMAIL = "test.user@example.com"
TEST_USER_PASSWORD = "correct-password-123"


@pytest.fixture
def app():
    flask_app = create_app(TestConfig)

    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def seeded_user(app):
    """Creates one known user directly in the test database, with a
    real Werkzeug password hash, for the login tests to authenticate
    against."""
    with app.app_context():
        user = User(
            email=TEST_USER_EMAIL,
            password_hash=generate_password_hash(TEST_USER_PASSWORD),
        )
        db.session.add(user)
        db.session.commit()
        return user.id


@pytest.fixture
def logged_in_client(client, seeded_user):
    """A test client that is already logged in as the seeded user.

    Every future CRM module's tests (contacts, leads, deals,
    activities, dashboard) need an authenticated session to reach
    their routes at all, since every one of those routes is
    @login_required -- this fixture is the one place that logs in, so
    each test file doesn't repeat that boilerplate.
    """
    client.post(
        "/login",
        data={"email": TEST_USER_EMAIL, "password": TEST_USER_PASSWORD},
        follow_redirects=True,
    )
    return client


@pytest.fixture
def make_contact(app):
    """Factory fixture: creates a Contact row directly in the test
    database, for tests that need an existing contact to work with
    (e.g. testing the deletion rules). Returns the new contact's id.
    Reused by later modules too (Deals/Activities both link to a
    contact)."""

    def _make(**kwargs):
        kwargs.setdefault("name", "Test Contact")
        with app.app_context():
            contact = Contact(**kwargs)
            db.session.add(contact)
            db.session.commit()
            return contact.id

    return _make
