"""
Tests for the M1 shared scaffolding: the `logged_in_client` fixture
and the shared navigation bar in base.html.

The real per-module navigation tests (Contacts/Leads/Deals/Activities
links) are added in their own milestones, once those pages exist --
this file only proves the scaffolding itself works.
"""

from app.models import (
    ACTIVITY_STATUSES,
    ACTIVITY_TYPES,
    DEAL_STAGES,
    LEAD_PRIORITIES,
    LEAD_STATUSES,
    _in_list_sql,
)


def test_logged_in_client_fixture_is_authenticated(logged_in_client):
    """The fixture itself must actually produce a logged-in session,
    since every future module's tests depend on it. Reaching the real
    dashboard (rather than being redirected to /login) is what proves
    it, now that M6 replaced the old "Logged in as ..." placeholder."""
    response = logged_in_client.get("/", follow_redirects=True)

    assert response.status_code == 200
    assert b"Dashboard" in response.data


def test_navbar_renders_brand_and_dashboard_link_when_authenticated(logged_in_client):
    response = logged_in_client.get("/")

    assert response.status_code == 200
    assert b"ClientFlow CRM" in response.data
    assert b"Dashboard" in response.data
    assert b"Log out" in response.data


def test_navbar_hides_authenticated_links_when_logged_out(client):
    response = client.get("/login")

    assert response.status_code == 200
    assert b"Log out" not in response.data
    assert b"Dashboard" not in response.data


def test_choice_list_constants_match_their_check_constraints():
    """Guards against the choice-list constants (app/models.py) and
    their CheckConstraint SQL text ever being edited out of sync with
    each other -- the whole point of introducing a single source of
    truth in this milestone."""
    assert _in_list_sql("priority", LEAD_PRIORITIES) == "priority IN ('Low', 'Medium', 'High')"
    assert _in_list_sql("status", LEAD_STATUSES) == "status IN ('New', 'Contacted', 'Qualified', 'Lost')"
    assert _in_list_sql("stage", DEAL_STAGES) == "stage IN ('New', 'Qualified', 'Proposal', 'Won', 'Lost')"
    assert _in_list_sql("type", ACTIVITY_TYPES) == "type IN ('call', 'meeting', 'task', 'note')"
    assert _in_list_sql("status", ACTIVITY_STATUSES) == "status IN ('Pending', 'Complete')"
