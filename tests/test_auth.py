"""
Authentication test suite.

Covers exactly the six scenarios from the authentication design review:
successful login, invalid password, unknown email, logout, session
persistence, and protected-route redirection.
"""

from tests.conftest import TEST_USER_EMAIL, TEST_USER_PASSWORD


def _login(client, email, password):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=True,
    )


def test_login_success(client, seeded_user):
    response = _login(client, TEST_USER_EMAIL, TEST_USER_PASSWORD)

    assert response.status_code == 200
    # Landing on the real dashboard (not redirected back to /login) is
    # what proves the login actually succeeded, now that M6 replaced
    # the old "Logged in as ..." placeholder page.
    assert b"Dashboard" in response.data


def test_login_invalid_password(client, seeded_user):
    response = _login(client, TEST_USER_EMAIL, "the-wrong-password")

    assert response.status_code == 200
    assert b"Invalid email or password." in response.data
    # Should still be on the login page, not logged in.
    assert b"Logged in as" not in response.data


def test_login_unknown_email(client, seeded_user):
    response = _login(client, "nobody@example.com", "whatever-password")

    assert response.status_code == 200
    assert b"Invalid email or password." in response.data
    assert b"Logged in as" not in response.data


def test_unknown_email_and_wrong_password_give_identical_message(client, seeded_user):
    """Proves requirement #13: a failed login never reveals whether
    the email exists."""
    wrong_password_response = _login(client, TEST_USER_EMAIL, "the-wrong-password")
    unknown_email_response = _login(client, "nobody@example.com", "whatever-password")

    assert b"Invalid email or password." in wrong_password_response.data
    assert b"Invalid email or password." in unknown_email_response.data


def test_logout(client, seeded_user):
    _login(client, TEST_USER_EMAIL, TEST_USER_PASSWORD)

    # Logout is POST-only (CSRF-protected) -- see test_logout_rejects_get
    # for the other half of this requirement.
    logout_response = client.post("/logout", follow_redirects=True)
    assert b"You have been logged out." in logout_response.data

    # The protected page should no longer be reachable.
    protected_response = client.get("/", follow_redirects=True)
    assert b"Please log in to access this page." in protected_response.data


def test_logout_rejects_get(client, seeded_user):
    """Logout must only be reachable via POST, so it is covered by
    CSRF protection -- a GET request (e.g. a plain link, or an
    attacker's <img src="/logout">) must not be able to log the user
    out."""
    _login(client, TEST_USER_EMAIL, TEST_USER_PASSWORD)

    get_response = client.get("/logout")
    assert get_response.status_code == 405

    # Still logged in -- the rejected GET must not have logged us out.
    # Reaching the dashboard (rather than being bounced to /login)
    # proves the session survived.
    still_authenticated_response = client.get("/", follow_redirects=True)
    assert b"Dashboard" in still_authenticated_response.data


def test_session_persistence(client, seeded_user):
    _login(client, TEST_USER_EMAIL, TEST_USER_PASSWORD)

    # A second, separate request with the same client (same session
    # cookie) should still be authenticated, without logging in again.
    second_response = client.get("/", follow_redirects=True)

    assert second_response.status_code == 200
    assert b"Dashboard" in second_response.data


def test_protected_route_redirects_when_logged_out(client):
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
