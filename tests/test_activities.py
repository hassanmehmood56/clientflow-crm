"""
Activities module test suite.

Covers creation (success, required/whitespace-only title, invalid
type/status, optional due date, optional vs. valid contact, invalid
or stale contact ids), listing/filtering (status and type, including
both empty states), editing (including clearing a contact back to
none), deletion, a regression check that Contact deletion still
preserves activities and sets contact_id to NULL (now proven through
the real route, not just the ORM), login protection, CSRF protection,
and database-level NOT NULL enforcement on title (the M5 migration).

Reuses the existing `make_contact` fixture from tests/conftest.py (no
new fixtures added -- conftest.py is not one of this milestone's
approved files).
"""

from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Activity, Contact
from app.utils import local_today


def _local_today(app):
    """The same Asia/Karachi "today" the routes use, so date-boundary
    tests are correct whatever time zone the test machine is in."""
    with app.app_context():
        return local_today()


def _make_activity(app, **kwargs):
    kwargs.setdefault("type", "call")
    kwargs.setdefault("title", "Test Activity")
    with app.app_context():
        activity = Activity(**kwargs)
        db.session.add(activity)
        db.session.commit()
        return activity.id


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


def test_create_activity_success(logged_in_client):
    response = logged_in_client.post(
        "/activities/new",
        data={"type": "call", "title": "Follow up call", "status": "Pending", "contact_id": 0},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"created." in response.data
    assert b"Follow up call" in response.data


def test_create_activity_validation_failure_empty_title(logged_in_client):
    response = logged_in_client.post(
        "/activities/new",
        data={"type": "call", "title": "", "status": "Pending", "contact_id": 0},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Enter a title." in response.data


def test_create_activity_rejects_whitespace_only_title(logged_in_client, app):
    response = logged_in_client.post(
        "/activities/new",
        data={"type": "call", "title": "   ", "status": "Pending", "contact_id": 0},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Enter a title." in response.data
    with app.app_context():
        assert Activity.query.count() == 0


def test_create_activity_rejects_invalid_type(logged_in_client, app):
    response = logged_in_client.post(
        "/activities/new",
        data={"type": "email", "title": "Bad Type", "status": "Pending", "contact_id": 0},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with app.app_context():
        assert Activity.query.filter_by(title="Bad Type").first() is None


def test_create_activity_rejects_invalid_status(logged_in_client, app):
    response = logged_in_client.post(
        "/activities/new",
        data={"type": "call", "title": "Bad Status", "status": "Archived", "contact_id": 0},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with app.app_context():
        assert Activity.query.filter_by(title="Bad Status").first() is None


def test_create_activity_accepts_blank_due_date(logged_in_client, app):
    logged_in_client.post(
        "/activities/new",
        data={"type": "task", "title": "No Due Date", "due_date": "", "status": "Pending", "contact_id": 0},
        follow_redirects=True,
    )

    with app.app_context():
        activity = Activity.query.filter_by(title="No Due Date").first()
        assert activity is not None
        assert activity.due_date is None


def test_create_activity_accepts_due_date(logged_in_client, app):
    logged_in_client.post(
        "/activities/new",
        data={
            "type": "task",
            "title": "Has Due Date",
            "due_date": "2027-01-15",
            "status": "Pending",
            "contact_id": 0,
        },
        follow_redirects=True,
    )

    with app.app_context():
        activity = Activity.query.filter_by(title="Has Due Date").first()
        assert activity is not None
        assert activity.due_date == date(2027, 1, 15)


def test_create_activity_without_contact_succeeds(logged_in_client, app):
    logged_in_client.post(
        "/activities/new",
        data={"type": "note", "title": "No Contact Activity", "status": "Pending", "contact_id": 0},
        follow_redirects=True,
    )

    with app.app_context():
        activity = Activity.query.filter_by(title="No Contact Activity").first()
        assert activity is not None
        assert activity.contact_id is None


def test_create_activity_with_valid_contact_succeeds(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Alice Contact")

    logged_in_client.post(
        "/activities/new",
        data={"type": "meeting", "title": "With Contact", "status": "Pending", "contact_id": contact_id},
        follow_redirects=True,
    )

    with app.app_context():
        activity = Activity.query.filter_by(title="With Contact").first()
        assert activity is not None
        assert activity.contact_id == contact_id


def test_create_activity_rejects_invalid_contact_id(logged_in_client, app):
    response = logged_in_client.post(
        "/activities/new",
        data={"type": "call", "title": "Bad Contact", "status": "Pending", "contact_id": 999999},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with app.app_context():
        assert Activity.query.filter_by(title="Bad Contact").first() is None


def test_create_activity_rejects_stale_deleted_contact_id(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Doomed Contact")
    with app.app_context():
        db.session.delete(db.session.get(Contact, contact_id))
        db.session.commit()

    response = logged_in_client.post(
        "/activities/new",
        data={"type": "call", "title": "Stale Contact", "status": "Pending", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with app.app_context():
        assert Activity.query.filter_by(title="Stale Contact").first() is None


# ---------------------------------------------------------------------------
# List / filter
# ---------------------------------------------------------------------------


def test_list_activities_shows_created_activity(logged_in_client, app):
    _make_activity(app, title="Listed Activity")

    response = logged_in_client.get("/activities/")
    assert b"Listed Activity" in response.data


def test_list_activities_empty_state(logged_in_client):
    response = logged_in_client.get("/activities/")
    assert b"No activities yet" in response.data


def test_filter_by_status(logged_in_client, app):
    _make_activity(app, title="Pending Activity", status="Pending")
    _make_activity(app, title="Complete Activity", status="Complete")

    response = logged_in_client.get("/activities/?status=Complete")
    assert b"Complete Activity" in response.data
    assert b"Pending Activity" not in response.data


def test_filter_by_type(logged_in_client, app):
    _make_activity(app, title="Call Activity", type="call")
    _make_activity(app, title="Note Activity", type="note")

    response = logged_in_client.get("/activities/?type=note")
    assert b"Note Activity" in response.data
    assert b"Call Activity" not in response.data


# ---------------------------------------------------------------------------
# Overdue row highlighting (server-calculated local date, UI refinement
# correction -- replaces an earlier client-side UTC date check)
# ---------------------------------------------------------------------------


def test_pending_activity_due_yesterday_is_marked_overdue(logged_in_client, app):
    _make_activity(app, title="Overdue Activity", status="Pending", due_date=_local_today(app) - timedelta(days=1))

    response = logged_in_client.get("/activities/")
    assert b"cf-row-overdue" in response.data


def test_pending_activity_due_today_is_not_marked_overdue(logged_in_client, app):
    _make_activity(app, title="Due Today Activity", status="Pending", due_date=_local_today(app))

    response = logged_in_client.get("/activities/")
    assert b"cf-row-overdue" not in response.data


def test_pending_activity_due_tomorrow_is_not_marked_overdue(logged_in_client, app):
    _make_activity(app, title="Due Tomorrow Activity", status="Pending", due_date=_local_today(app) + timedelta(days=1))

    response = logged_in_client.get("/activities/")
    assert b"cf-row-overdue" not in response.data


def test_completed_activity_due_yesterday_is_not_marked_overdue(logged_in_client, app):
    _make_activity(app, title="Completed Overdue Activity", status="Complete", due_date=_local_today(app) - timedelta(days=1))

    response = logged_in_client.get("/activities/")
    assert b"cf-row-overdue" not in response.data


def test_activity_without_due_date_is_not_marked_overdue(logged_in_client, app):
    _make_activity(app, title="No Due Date Activity", status="Pending")

    response = logged_in_client.get("/activities/")
    assert b"cf-row-overdue" not in response.data


# ---------------------------------------------------------------------------
# Edit / delete
# ---------------------------------------------------------------------------


def test_edit_activity_updates_fields(logged_in_client, app):
    activity_id = _make_activity(app, title="Editable Activity", status="Pending")

    response = logged_in_client.post(
        f"/activities/{activity_id}/edit",
        data={"type": "task", "title": "Edited Activity", "status": "Complete", "contact_id": 0},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"updated." in response.data
    with app.app_context():
        activity = db.session.get(Activity, activity_id)
        assert activity.title == "Edited Activity"
        assert activity.status == "Complete"


def test_edit_activity_can_clear_contact(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Bob Contact")
    activity_id = _make_activity(app, title="Has Contact", contact_id=contact_id)

    logged_in_client.post(
        f"/activities/{activity_id}/edit",
        data={"type": "call", "title": "Has Contact", "status": "Pending", "contact_id": 0},
        follow_redirects=True,
    )

    with app.app_context():
        activity = db.session.get(Activity, activity_id)
        assert activity.contact_id is None


def test_delete_activity_success(logged_in_client, app):
    activity_id = _make_activity(app, title="Deletable Activity")

    response = logged_in_client.post(f"/activities/{activity_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"deleted." in response.data
    with app.app_context():
        assert db.session.get(Activity, activity_id) is None


# ---------------------------------------------------------------------------
# Regression: Contact deletion preserves activities (through the real route)
# ---------------------------------------------------------------------------


def test_contact_deletion_preserves_route_created_activity_and_sets_contact_id_null(
    logged_in_client, make_contact, app
):
    contact_id = make_contact(name="Carol Contact")

    logged_in_client.post(
        "/activities/new",
        data={"type": "call", "title": "Survivor Activity", "status": "Pending", "contact_id": contact_id},
        follow_redirects=True,
    )
    with app.app_context():
        activity_id = Activity.query.filter_by(title="Survivor Activity").first().id

    response = logged_in_client.post(f"/contacts/{contact_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"deleted." in response.data
    with app.app_context():
        assert db.session.get(Contact, contact_id) is None
        activity = db.session.get(Activity, activity_id)
        assert activity is not None
        assert activity.contact_id is None


# ---------------------------------------------------------------------------
# Authentication / CSRF
# ---------------------------------------------------------------------------


def test_activities_routes_require_login(client, app):
    activity_id = _make_activity(app, title="Protected Activity")

    for path in ("/activities/", "/activities/new", f"/activities/{activity_id}/edit"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_delete_requires_valid_csrf_token():
    """Real, CSRF-enabled app (TestConfig normally disables CSRF for
    convenience) -- a POST with no csrf_token field must be rejected,
    and the activity must survive."""
    from werkzeug.security import generate_password_hash

    from app import create_app
    from app.models import User
    from config import TestConfig

    class CsrfEnabledTestConfig(TestConfig):
        WTF_CSRF_ENABLED = True

    csrf_app = create_app(CsrfEnabledTestConfig)

    with csrf_app.app_context():
        db.create_all()
        db.session.add(
            User(email="csrf.user@example.com", password_hash=generate_password_hash("pw123456"))
        )
        activity = Activity(type="call", title="Protected Activity")
        db.session.add(activity)
        db.session.commit()
        activity_id = activity.id

    csrf_client = csrf_app.test_client()
    csrf_client.post(
        "/login",
        data={"email": "csrf.user@example.com", "password": "pw123456"},
        follow_redirects=True,
    )

    try:
        response = csrf_client.post(f"/activities/{activity_id}/delete")
        assert response.status_code == 400

        with csrf_app.app_context():
            assert db.session.get(Activity, activity_id) is not None
    finally:
        with csrf_app.app_context():
            db.session.remove()
            db.drop_all()


# ---------------------------------------------------------------------------
# Database-level NOT NULL enforcement (the M5 migration)
# ---------------------------------------------------------------------------


def test_title_not_null_enforced_at_db_level(app):
    """Proves the migration actually took effect at the database
    layer, not just in the form: inserting a NULL title directly via
    the ORM (bypassing ActivityForm entirely) must fail."""
    with app.app_context():
        activity = Activity(type="call", title=None)
        db.session.add(activity)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
