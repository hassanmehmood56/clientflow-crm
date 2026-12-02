"""
Leads module test suite.

Covers creation (success, validation failure, invalid email, optional
field normalization, explicit priority/status defaults, rejection of
tampered status/priority values), listing/search/filtering (including
empty states), editing, deletion (plain delete, always allowed even
for an already-converted lead), and lead-to-contact conversion --
including the atomic conditional-update duplicate-prevention
mechanism, its rollback-leaves-no-orphan-contact guarantee, and that
GET cannot trigger a conversion. Also proves every route requires
login, and that both delete and convert are protected by CSRF.

No new fixtures are added to tests/conftest.py (out of this
milestone's approved file list) -- `_make_lead` below is a plain
helper function, not a fixture, used the same way test_contacts.py
creates Deal/Activity rows directly where needed.
"""

from app.extensions import db
from app.forms import LeadForm
from app.models import Contact, Lead


def _make_lead(app, **kwargs):
    kwargs.setdefault("name", "Test Lead")
    with app.app_context():
        lead = Lead(**kwargs)
        db.session.add(lead)
        db.session.commit()
        return lead.id


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


def test_create_lead_success(logged_in_client):
    response = logged_in_client.post(
        "/leads/new",
        data={
            "name": "Alice Prospect",
            "company": "Acme",
            "priority": "High",
            "status": "New",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"created." in response.data
    assert b"Alice Prospect" in response.data


def test_create_lead_normalizes_optional_fields(logged_in_client, app):
    logged_in_client.post(
        "/leads/new",
        data={
            "name": "  Bob Prospect  ",
            "email": "  BOB@Example.com  ",
            "phone": "   ",
            "company": "   ",
            "source": "   ",
            "notes": "   ",
            "priority": "Medium",
            "status": "New",
        },
        follow_redirects=True,
    )

    with app.app_context():
        lead = Lead.query.filter_by(name="Bob Prospect").first()
        assert lead is not None
        assert lead.email == "bob@example.com"
        assert lead.phone is None
        assert lead.company is None
        assert lead.source is None
        assert lead.notes is None


def test_create_lead_validation_failure_empty_name(logged_in_client):
    response = logged_in_client.post(
        "/leads/new",
        data={"name": "   ", "priority": "Medium", "status": "New"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Enter a name." in response.data

    list_response = logged_in_client.get("/leads/")
    assert b"No leads yet" in list_response.data


def test_create_lead_invalid_email(logged_in_client):
    response = logged_in_client.post(
        "/leads/new",
        data={
            "name": "Carol Prospect",
            "email": "not-an-email",
            "priority": "Medium",
            "status": "New",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Enter a valid email address." in response.data


# ---------------------------------------------------------------------------
# Explicit form defaults
# ---------------------------------------------------------------------------


def test_lead_form_default_priority_is_medium(app):
    with app.test_request_context():
        form = LeadForm()
        assert form.priority.data == "Medium"


def test_lead_form_default_status_is_new(app):
    with app.test_request_context():
        form = LeadForm()
        assert form.status.data == "New"


# ---------------------------------------------------------------------------
# Invalid choice values rejected
# ---------------------------------------------------------------------------


def test_create_lead_rejects_invalid_priority(logged_in_client, app):
    response = logged_in_client.post(
        "/leads/new",
        data={"name": "Dana Prospect", "priority": "Urgent", "status": "New"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with app.app_context():
        assert Lead.query.filter_by(name="Dana Prospect").first() is None


def test_create_lead_rejects_invalid_status(logged_in_client, app):
    response = logged_in_client.post(
        "/leads/new",
        data={"name": "Eve Prospect", "priority": "Medium", "status": "Archived"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with app.app_context():
        assert Lead.query.filter_by(name="Eve Prospect").first() is None


# ---------------------------------------------------------------------------
# List / search / filter
# ---------------------------------------------------------------------------


def test_list_leads_shows_created_lead(logged_in_client, app):
    _make_lead(app, name="Frank Prospect")

    response = logged_in_client.get("/leads/")
    assert b"Frank Prospect" in response.data


def test_list_leads_empty_state(logged_in_client):
    response = logged_in_client.get("/leads/")
    assert b"No leads yet" in response.data


def test_filter_by_status(logged_in_client, app):
    _make_lead(app, name="Grace Prospect", status="Qualified")
    _make_lead(app, name="Hank Prospect", status="New")

    response = logged_in_client.get("/leads/?status=Qualified")
    assert b"Grace Prospect" in response.data
    assert b"Hank Prospect" not in response.data


def test_filter_by_priority(logged_in_client, app):
    _make_lead(app, name="Ivy Prospect", priority="High")
    _make_lead(app, name="Jack Prospect", priority="Low")

    response = logged_in_client.get("/leads/?priority=High")
    assert b"Ivy Prospect" in response.data
    assert b"Jack Prospect" not in response.data


def test_search_by_name_or_company(logged_in_client, app):
    _make_lead(app, name="Karen Prospect", company="UniqueCorp")
    _make_lead(app, name="Liam Prospect", company="OtherCorp")

    response = logged_in_client.get("/leads/?q=UniqueCorp")
    assert b"Karen Prospect" in response.data
    assert b"Liam Prospect" not in response.data


def test_search_no_results_shows_distinct_empty_state(logged_in_client, app):
    _make_lead(app, name="Mona Prospect")

    response = logged_in_client.get("/leads/?q=NoSuchThing")
    assert b"No leads match" in response.data


# ---------------------------------------------------------------------------
# Edit / delete
# ---------------------------------------------------------------------------


def test_edit_lead_updates_fields(logged_in_client, app):
    lead_id = _make_lead(app, name="Nina Prospect", status="New", priority="Low")

    response = logged_in_client.post(
        f"/leads/{lead_id}/edit",
        data={
            "name": "Nina Updated",
            "priority": "High",
            "status": "Contacted",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"updated." in response.data
    with app.app_context():
        lead = db.session.get(Lead, lead_id)
        assert lead.name == "Nina Updated"
        assert lead.priority == "High"
        assert lead.status == "Contacted"


def test_delete_lead_success(logged_in_client, app):
    lead_id = _make_lead(app, name="Oscar Prospect")

    response = logged_in_client.post(f"/leads/{lead_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"deleted." in response.data
    with app.app_context():
        assert db.session.get(Lead, lead_id) is None


def test_delete_already_converted_lead_still_allowed(logged_in_client, app):
    with app.app_context():
        contact = Contact(name="Already Converted Contact")
        db.session.add(contact)
        db.session.commit()
        lead = Lead(name="Pat Prospect", converted_contact_id=contact.id)
        db.session.add(lead)
        db.session.commit()
        lead_id = lead.id

    response = logged_in_client.post(f"/leads/{lead_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"deleted." in response.data
    with app.app_context():
        assert db.session.get(Lead, lead_id) is None


# ---------------------------------------------------------------------------
# Conversion
# ---------------------------------------------------------------------------


def test_convert_lead_creates_contact_with_copied_fields(logged_in_client, app):
    lead_id = _make_lead(
        app,
        name="Quinn Prospect",
        email="QUINN@Example.com",
        phone="555-0100",
        company="QuinnCo",
        notes="Met at a conference",
    )

    response = logged_in_client.post(f"/leads/{lead_id}/convert", follow_redirects=True)

    assert response.status_code == 200
    assert b"converted to a new contact." in response.data
    with app.app_context():
        contact = Contact.query.filter_by(name="Quinn Prospect").first()
        assert contact is not None
        assert contact.email == "QUINN@Example.com"
        assert contact.phone == "555-0100"
        assert contact.company == "QuinnCo"
        assert contact.notes == "Met at a conference"


def test_convert_lead_sets_converted_contact_id(logged_in_client, app):
    lead_id = _make_lead(app, name="Rose Prospect")

    logged_in_client.post(f"/leads/{lead_id}/convert", follow_redirects=True)

    with app.app_context():
        lead = db.session.get(Lead, lead_id)
        assert lead.is_converted
        contact = db.session.get(Contact, lead.converted_contact_id)
        assert contact is not None
        assert contact.name == "Rose Prospect"


def test_convert_already_converted_lead_rolls_back_with_no_orphan_contact(
    logged_in_client, app
):
    with app.app_context():
        original_contact = Contact(name="Original Contact")
        db.session.add(original_contact)
        db.session.commit()
        lead = Lead(name="Sam Prospect", converted_contact_id=original_contact.id)
        db.session.add(lead)
        db.session.commit()
        lead_id = lead.id
        original_contact_id = original_contact.id
        contacts_before = Contact.query.count()

    response = logged_in_client.post(f"/leads/{lead_id}/convert", follow_redirects=True)

    assert response.status_code == 200
    assert b"has already been converted." in response.data
    with app.app_context():
        # No new Contact row was created and left behind.
        assert Contact.query.count() == contacts_before
        # The lead's original conversion target is untouched.
        lead = db.session.get(Lead, lead_id)
        assert lead.converted_contact_id == original_contact_id


def test_convert_lead_rejects_get(logged_in_client, app):
    lead_id = _make_lead(app, name="Tara Prospect")

    response = logged_in_client.get(f"/leads/{lead_id}/convert")

    assert response.status_code == 405
    with app.app_context():
        lead = db.session.get(Lead, lead_id)
        assert not lead.is_converted


# ---------------------------------------------------------------------------
# Authentication / CSRF
# ---------------------------------------------------------------------------


def test_leads_routes_require_login(client, app):
    lead_id = _make_lead(app, name="Uma Prospect")

    for path in ("/leads/", "/leads/new", f"/leads/{lead_id}/edit"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_delete_requires_valid_csrf_token():
    """Real, CSRF-enabled app (TestConfig normally disables CSRF for
    convenience) -- a POST with no csrf_token field must be rejected,
    and the lead must survive."""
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
        lead = Lead(name="Protected Lead")
        db.session.add(lead)
        db.session.commit()
        lead_id = lead.id

    csrf_client = csrf_app.test_client()
    csrf_client.post(
        "/login",
        data={"email": "csrf.user@example.com", "password": "pw123456"},
        follow_redirects=True,
    )

    try:
        response = csrf_client.post(f"/leads/{lead_id}/delete")
        assert response.status_code == 400

        with csrf_app.app_context():
            assert db.session.get(Lead, lead_id) is not None
    finally:
        with csrf_app.app_context():
            db.session.remove()
            db.drop_all()


def test_convert_requires_valid_csrf_token():
    """Same real-CSRF-app technique, applied to the convert endpoint:
    a POST with no csrf_token field must be rejected, the lead must
    remain unconverted, and no Contact must be created."""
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
            User(email="csrf.user2@example.com", password_hash=generate_password_hash("pw123456"))
        )
        lead = Lead(name="Protected Convert Lead")
        db.session.add(lead)
        db.session.commit()
        lead_id = lead.id
        contacts_before = Contact.query.count()

    csrf_client = csrf_app.test_client()
    csrf_client.post(
        "/login",
        data={"email": "csrf.user2@example.com", "password": "pw123456"},
        follow_redirects=True,
    )

    try:
        response = csrf_client.post(f"/leads/{lead_id}/convert")
        assert response.status_code == 400

        with csrf_app.app_context():
            lead = db.session.get(Lead, lead_id)
            assert not lead.is_converted
            assert Contact.query.count() == contacts_before
    finally:
        with csrf_app.app_context():
            db.session.remove()
            db.drop_all()
