"""
Dashboard test suite.

Covers the summary counts, Decimal-safe financial aggregation (Open
Pipeline Value / Won Deal Value, with Lost deals excluded from both),
the three "recent" lists (capped at 5, ordered by created_at desc),
the Overdue/Upcoming activity split (Pending + due_date comparison,
with Complete activities and null due_dates excluded from both),
empty states, and authentication protection.

No new fixtures are added to tests/conftest.py (out of this
milestone's approved scope) -- the _make_lead/_make_deal/_make_activity
helpers below are plain functions, same pattern already used in
tests/test_leads.py, tests/test_deals.py, and tests/test_activities.py.
"""

from datetime import date, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import Activity, Deal, Lead
from app.utils import local_today


def _local_today(app):
    """The same Asia/Karachi "today" the dashboard route uses."""
    with app.app_context():
        return local_today()


def _make_lead(app, **kwargs):
    kwargs.setdefault("name", "Test Lead")
    with app.app_context():
        lead = Lead(**kwargs)
        db.session.add(lead)
        db.session.commit()
        return lead.id


def _make_deal(app, contact_id, **kwargs):
    kwargs.setdefault("title", "Test Deal")
    kwargs.setdefault("value", Decimal("100.00"))
    with app.app_context():
        deal = Deal(contact_id=contact_id, **kwargs)
        db.session.add(deal)
        db.session.commit()
        return deal.id


def _make_activity(app, **kwargs):
    kwargs.setdefault("type", "call")
    kwargs.setdefault("title", "Test Activity")
    with app.app_context():
        activity = Activity(**kwargs)
        db.session.add(activity)
        db.session.commit()
        return activity.id


# ---------------------------------------------------------------------------
# 1. Summary counts
# ---------------------------------------------------------------------------


def test_dashboard_shows_correct_summary_counts_with_no_data(logged_in_client):
    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'data-testid="stat-total-contacts">0<' in html
    assert 'data-testid="stat-total-leads">0<' in html
    assert 'data-testid="stat-total-deals">0<' in html
    assert 'data-testid="stat-active-deals">0<' in html
    assert 'data-testid="stat-open-pipeline-value">0.00<' in html
    assert 'data-testid="stat-won-deal-value">0.00<' in html


# ---------------------------------------------------------------------------
# 2-4. Active deals / Open Pipeline Value / Won Deal Value
# ---------------------------------------------------------------------------


def test_dashboard_active_deals_and_values_exclude_lost(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Dashboard Contact")
    _make_deal(app, contact_id, title="New Deal", stage="New", value=Decimal("100.00"))
    _make_deal(app, contact_id, title="Qualified Deal", stage="Qualified", value=Decimal("200.00"))
    _make_deal(app, contact_id, title="Proposal Deal", stage="Proposal", value=Decimal("300.00"))
    _make_deal(app, contact_id, title="Won Deal", stage="Won", value=Decimal("500.00"))
    # Deliberately large, distinctive value: if Lost ever leaked into
    # either sum, the totals below would be obviously wrong.
    _make_deal(app, contact_id, title="Lost Deal", stage="Lost", value=Decimal("9999.00"))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    assert 'data-testid="stat-total-deals">5<' in html
    assert 'data-testid="stat-active-deals">3<' in html
    assert 'data-testid="stat-open-pipeline-value">600.00<' in html
    assert 'data-testid="stat-won-deal-value">500.00<' in html
    assert "9999.00" not in html


def test_dashboard_open_pipeline_value_is_zero_when_no_active_deals(
    logged_in_client, make_contact, app
):
    """Proves the Decimal-safe aggregation returns 0.00, not an error
    or a blank value, when nothing matches the active stages."""
    contact_id = make_contact(name="Only Won Contact")
    _make_deal(app, contact_id, title="Only Won Deal", stage="Won", value=Decimal("250.00"))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    assert 'data-testid="stat-open-pipeline-value">0.00<' in html
    assert 'data-testid="stat-won-deal-value">250.00<' in html


# ---------------------------------------------------------------------------
# 5. Recent records -- limited to five, ordered by created_at desc
# ---------------------------------------------------------------------------


def test_dashboard_recent_leads_limited_to_five_most_recent(logged_in_client, app):
    base = date(2027, 1, 1)
    for i in range(7):
        _make_lead(app, name=f"Lead {i}", created_at=base + timedelta(days=i))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    for i in range(2, 7):  # the 5 most recently created
        assert f"Lead {i}" in html
    for i in range(0, 2):  # the 2 oldest
        assert f"Lead {i}" not in html


def test_dashboard_recent_deals_limited_to_five_most_recent(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Recent Deals Contact")
    base = date(2027, 1, 1)
    for i in range(7):
        _make_deal(app, contact_id, title=f"Deal {i}", created_at=base + timedelta(days=i))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    for i in range(2, 7):
        assert f"Deal {i}" in html
    for i in range(0, 2):
        assert f"Deal {i}" not in html


def test_dashboard_recent_activities_limited_to_five_most_recent(logged_in_client, app):
    base = date(2027, 1, 1)
    for i in range(7):
        _make_activity(app, title=f"Activity {i}", created_at=base + timedelta(days=i))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    for i in range(2, 7):
        assert f"Activity {i}" in html
    for i in range(0, 2):
        assert f"Activity {i}" not in html


# ---------------------------------------------------------------------------
# 6-8. Overdue / Upcoming activity split
# ---------------------------------------------------------------------------


def _overdue_and_upcoming_sections(html):
    """Isolate just the Overdue and Upcoming sections from the full
    page, splitting on both headings. This deliberately excludes the
    earlier "Recent Activities" section: the same activity can
    legitimately appear there too (it is an unconditional recency
    list, not filtered by status/due_date), so including it would
    make assertions about the Overdue/Upcoming split unreliable."""
    _, rest = html.split("Overdue Activities", 1)
    overdue_section, upcoming_section = rest.split("Upcoming Activities", 1)
    return overdue_section, upcoming_section


def test_dashboard_overdue_and_upcoming_activities_separated_correctly(logged_in_client, app):
    today = _local_today(app)
    _make_activity(app, title="Overdue One", status="Pending", due_date=today - timedelta(days=2))
    _make_activity(app, title="Overdue Two", status="Pending", due_date=today - timedelta(days=1))
    _make_activity(app, title="Upcoming Today", status="Pending", due_date=today)
    _make_activity(app, title="Upcoming Later", status="Pending", due_date=today + timedelta(days=5))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    overdue_section, upcoming_section = _overdue_and_upcoming_sections(html)

    assert "Overdue One" in overdue_section
    assert "Overdue Two" in overdue_section
    assert "Overdue One" not in upcoming_section
    assert "Overdue Two" not in upcoming_section

    # due_date == today belongs to Upcoming, not Overdue (boundary check).
    assert "Upcoming Today" in upcoming_section
    assert "Upcoming Today" not in overdue_section
    assert "Upcoming Later" in upcoming_section
    assert "Upcoming Later" not in overdue_section


def test_dashboard_activities_without_due_date_excluded_from_both_sections(logged_in_client, app):
    _make_activity(app, title="No Due Date Activity", status="Pending", due_date=None)

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    overdue_section, upcoming_section = _overdue_and_upcoming_sections(html)
    assert "No Due Date Activity" not in overdue_section
    assert "No Due Date Activity" not in upcoming_section


def test_dashboard_completed_activities_excluded_from_both_sections(logged_in_client, app):
    today = _local_today(app)
    _make_activity(app, title="Completed Overdue", status="Complete", due_date=today - timedelta(days=1))
    _make_activity(app, title="Completed Upcoming", status="Complete", due_date=today + timedelta(days=1))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    overdue_section, upcoming_section = _overdue_and_upcoming_sections(html)
    assert "Completed Overdue" not in overdue_section
    assert "Completed Upcoming" not in upcoming_section


# ---------------------------------------------------------------------------
# Deal stage distribution (UI redesign addition -- real per-stage counts)
# ---------------------------------------------------------------------------


def test_dashboard_stage_distribution_reflects_actual_counts(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Stage Distribution Contact")
    _make_deal(app, contact_id, title="New Deal", stage="New", value=Decimal("100.00"))
    _make_deal(app, contact_id, title="Qualified Deal", stage="Qualified", value=Decimal("100.00"))
    _make_deal(app, contact_id, title="Second New Deal", stage="New", value=Decimal("100.00"))
    _make_deal(app, contact_id, title="Lost Deal", stage="Lost", value=Decimal("100.00"))

    response = logged_in_client.get("/")
    html = response.get_data(as_text=True)

    assert 'data-testid="stage-count-New">2<' in html
    assert 'data-testid="stage-count-Qualified">1<' in html
    assert 'data-testid="stage-count-Proposal">0<' in html
    assert 'data-testid="stage-count-Won">0<' in html
    assert 'data-testid="stage-count-Lost">1<' in html


def test_dashboard_stage_distribution_empty_state_with_no_deals(logged_in_client):
    response = logged_in_client.get("/")
    assert b"No deals yet." in response.data


# ---------------------------------------------------------------------------
# 9. Empty states
# ---------------------------------------------------------------------------


def test_dashboard_empty_states_when_no_data(logged_in_client):
    response = logged_in_client.get("/")

    assert response.status_code == 200
    assert b"No leads yet." in response.data
    assert b"No deals yet." in response.data
    assert b"No activities yet." in response.data
    assert b"Nothing overdue." in response.data
    assert b"Nothing upcoming." in response.data


# ---------------------------------------------------------------------------
# 10. Authentication protection
# ---------------------------------------------------------------------------


def test_dashboard_requires_login(client):
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
