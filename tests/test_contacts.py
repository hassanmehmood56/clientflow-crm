"""
Contacts module test suite.

Covers creation (success, validation failure, invalid email, optional
field normalization), listing/search (including both empty states),
editing, and the three deletion scenarios (safe delete, blocked by a
linked deal, blocked by a converted lead, allowed with only
activities linked -- which must preserve the activity and clear its
contact_id). Also proves every route requires login, and that the
delete route is actually protected by CSRF.
"""

from app.extensions import db
from app.models import Activity, Contact, Deal, Lead


def test_create_contact_success(logged_in_client):
    response = logged_in_client.post(
        "/contacts/new",
        data={"name": "Alice Example", "email": "alice@example.com", "company": "Acme"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"created." in response.data
    assert b"Alice Example" in response.data


def test_create_contact_normalizes_optional_fields(logged_in_client, app):
    logged_in_client.post(
        "/contacts/new",
        data={
            "name": "  Bob Example  ",
            "email": "  BOB@Example.com  ",
            "phone": "   ",
            "company": "   ",
            "notes": "   ",
        },
        follow_redirects=True,
    )

    with app.app_context():
        contact = Contact.query.filter_by(name="Bob Example").first()
        assert contact is not None
        assert contact.email == "bob@example.com"
        assert contact.phone is None
        assert contact.company is None
        assert contact.notes is None


def test_create_contact_validation_failure_empty_name(logged_in_client):
    response = logged_in_client.post(
        "/contacts/new", data={"name": "   "}, follow_redirects=True
    )

    assert response.status_code == 200
    assert b"Enter a name." in response.data

    list_response = logged_in_client.get("/contacts/")
    assert b"No contacts yet" in list_response.data


def test_create_contact_invalid_email(logged_in_client):
    response = logged_in_client.post(
        "/contacts/new",
        data={"name": "Carol Example", "email": "not-an-email"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Enter a valid email address." in response.data


def test_list_contacts_shows_created_contact(logged_in_client, make_contact):
    make_contact(name="Dana Example")

    response = logged_in_client.get("/contacts/")
    assert b"Dana Example" in response.data


def test_list_contacts_empty_state(logged_in_client):
    response = logged_in_client.get("/contacts/")
    assert b"No contacts yet" in response.data


def test_search_by_name(logged_in_client, make_contact):
    make_contact(name="Eve Searchable")
    make_contact(name="Frank Other")

    response = logged_in_client.get("/contacts/?q=searchable")
    assert b"Eve Searchable" in response.data
    assert b"Frank Other" not in response.data


def test_search_by_company(logged_in_client, make_contact):
    make_contact(name="Grace Example", company="UniqueCorp")
    make_contact(name="Hank Example", company="OtherCorp")

    response = logged_in_client.get("/contacts/?q=UniqueCorp")
    assert b"Grace Example" in response.data
    assert b"Hank Example" not in response.data


def test_search_no_results_shows_distinct_empty_state(logged_in_client, make_contact):
    make_contact(name="Ivy Example")

    response = logged_in_client.get("/contacts/?q=NoSuchThing")
    assert b"No contacts match" in response.data


def test_edit_contact_updates_fields(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Jack Example", company="OldCo")

    response = logged_in_client.post(
        f"/contacts/{contact_id}/edit",
        data={"name": "Jack Updated", "company": "NewCo"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"updated." in response.data
    with app.app_context():
        contact = db.session.get(Contact, contact_id)
        assert contact.name == "Jack Updated"
        assert contact.company == "NewCo"


def test_delete_contact_success_no_links(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Karen Example")

    response = logged_in_client.post(
        f"/contacts/{contact_id}/delete", follow_redirects=True
    )

    assert response.status_code == 200
    assert b"deleted." in response.data
    with app.app_context():
        assert db.session.get(Contact, contact_id) is None


def test_delete_contact_blocked_by_deal(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Liam Example")
    with app.app_context():
        db.session.add(Deal(title="Big Deal", value=100, contact_id=contact_id))
        db.session.commit()

    response = logged_in_client.post(
        f"/contacts/{contact_id}/delete", follow_redirects=True
    )

    assert response.status_code == 200
    assert b"linked deal" in response.data
    with app.app_context():
        assert db.session.get(Contact, contact_id) is not None


def test_delete_contact_blocked_by_converted_lead(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Mona Example")
    with app.app_context():
        db.session.add(Lead(name="Mona Lead", converted_contact_id=contact_id))
        db.session.commit()

    response = logged_in_client.post(
        f"/contacts/{contact_id}/delete", follow_redirects=True
    )

    assert response.status_code == 200
    assert b"converted lead" in response.data
    with app.app_context():
        assert db.session.get(Contact, contact_id) is not None


def test_delete_contact_allowed_with_only_activities(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Nina Example")
    with app.app_context():
        activity = Activity(type="call", title="Follow up", contact_id=contact_id)
        db.session.add(activity)
        db.session.commit()
        activity_id = activity.id

    response = logged_in_client.post(
        f"/contacts/{contact_id}/delete", follow_redirects=True
    )

    assert response.status_code == 200
    assert b"deleted." in response.data
    with app.app_context():
        assert db.session.get(Contact, contact_id) is None
        activity = db.session.get(Activity, activity_id)
        assert activity is not None
        assert activity.contact_id is None


def test_contacts_routes_require_login(client, make_contact):
    contact_id = make_contact(name="Oscar Example")

    for path in ("/contacts/", "/contacts/new", f"/contacts/{contact_id}/edit"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_delete_requires_valid_csrf_token():
    """Uses a real, CSRF-enabled app (TestConfig normally disables
    CSRF for convenience everywhere else) to prove the delete route
    is genuinely protected: a POST with no csrf_token field must be
    rejected, and the contact must survive."""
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
        contact = Contact(name="Protected Example")
        db.session.add(contact)
        db.session.commit()
        contact_id = contact.id

    csrf_client = csrf_app.test_client()
    csrf_client.post(
        "/login",
        data={"email": "csrf.user@example.com", "password": "pw123456"},
        follow_redirects=True,
    )

    try:
        response = csrf_client.post(f"/contacts/{contact_id}/delete")
        assert response.status_code == 400

        with csrf_app.app_context():
            assert db.session.get(Contact, contact_id) is not None
    finally:
        with csrf_app.app_context():
            db.session.remove()
            db.drop_all()
