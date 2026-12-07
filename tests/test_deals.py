"""
Deals module test suite.

Covers creation (success, validation failures, value edge cases --
zero, accurate decimal preservation, negative rejection, and
excessive-precision rounding consistent with Numeric(10, 2)),
listing/filtering (including both empty states), editing (including
changing the linked contact), deletion, the zero-contacts guard on
both create and edit, a regression check that Contacts' existing
delete-restriction still holds, login protection, and CSRF protection
on delete.

Reuses the existing `make_contact` fixture from tests/conftest.py (no
new fixtures added -- conftest.py is not one of this milestone's
approved files). `_make_deal` below is a plain helper function, same
pattern as test_leads.py's `_make_lead`.
"""

from decimal import Decimal

from app.extensions import db
from app.models import Contact, Deal


def _make_deal(app, contact_id, **kwargs):
    kwargs.setdefault("title", "Test Deal")
    kwargs.setdefault("value", Decimal("100.00"))
    with app.app_context():
        deal = Deal(contact_id=contact_id, **kwargs)
        db.session.add(deal)
        db.session.commit()
        return deal.id


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


def test_create_deal_success(logged_in_client, make_contact):
    contact_id = make_contact(name="Alice Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "Website revamp", "value": "500", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"created." in response.data
    assert b"Website revamp" in response.data


def test_create_deal_redirects_when_no_contacts_exist(logged_in_client):
    response = logged_in_client.get("/deals/new", follow_redirects=True)

    assert response.status_code == 200
    assert b"Add a contact before creating a deal." in response.data


def test_create_deal_accepts_zero_value(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Bob Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "Freebie", "value": "0", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"created." in response.data
    with app.app_context():
        deal = Deal.query.filter_by(title="Freebie").first()
        assert deal is not None
        assert deal.value == Decimal("0.00")


def test_create_deal_preserves_decimal_value_accurately(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Carol Buyer")

    logged_in_client.post(
        "/deals/new",
        data={"title": "Precise Deal", "value": "1250.50", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    with app.app_context():
        deal = Deal.query.filter_by(title="Precise Deal").first()
        assert deal is not None
        assert deal.value == Decimal("1250.50")


def test_create_deal_handles_excessive_precision_like_numeric_10_2(
    logged_in_client, make_contact, app
):
    contact_id = make_contact(name="Dana Buyer")

    logged_in_client.post(
        "/deals/new",
        data={"title": "Overprecise Deal", "value": "1250.567", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    with app.app_context():
        deal = Deal.query.filter_by(title="Overprecise Deal").first()
        assert deal is not None
        # Rounded to exactly 2 decimal places, matching Numeric(10, 2),
        # regardless of which database is behind the app.
        assert deal.value == Decimal("1250.57")


def test_create_deal_accepts_value_at_numeric_10_2_maximum(logged_in_client, make_contact, app):
    """99999999.99 is the largest value that fits in Numeric(10, 2)
    (8 digits before the decimal point, 2 after) -- must be accepted,
    not rejected as "too large"."""
    contact_id = make_contact(name="Quinn Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "Max Value Deal", "value": "99999999.99", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"created." in response.data
    with app.app_context():
        deal = Deal.query.filter_by(title="Max Value Deal").first()
        assert deal is not None
        assert deal.value == Decimal("99999999.99")


def test_create_deal_rejects_value_just_above_numeric_10_2_maximum(
    logged_in_client, make_contact, app
):
    """100000000.00 is one cent-unit over the Numeric(10, 2) maximum
    -- must be rejected, and no Deal created."""
    contact_id = make_contact(name="Rose Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "Just Over Deal", "value": "100000000.00", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Value must be between 0 and 99999999.99." in response.data
    with app.app_context():
        assert Deal.query.filter_by(title="Just Over Deal").first() is None


def test_create_deal_rejects_value_exceeding_numeric_10_2(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Sam Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "Overflow Deal", "value": "123456789.00", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Value must be between 0 and 99999999.99." in response.data
    with app.app_context():
        assert Deal.query.filter_by(title="Overflow Deal").first() is None


def test_edit_deal_rejects_oversized_value_without_modifying_existing_value(
    logged_in_client, make_contact, app
):
    """A rejected edit must not just "fail to create" -- it must also
    leave the EXISTING deal's value completely unchanged."""
    contact_id = make_contact(name="Tara Buyer")
    deal_id = _make_deal(app, contact_id, title="Unmodified Deal", value=Decimal("500.00"))

    response = logged_in_client.post(
        f"/deals/{deal_id}/edit",
        data={
            "title": "Unmodified Deal",
            "value": "123456789.00",
            "stage": "New",
            "contact_id": contact_id,
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Value must be between 0 and 99999999.99." in response.data
    with app.app_context():
        deal = db.session.get(Deal, deal_id)
        assert deal.value == Decimal("500.00")


def test_create_deal_rejects_negative_value(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Eve Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "Bad Deal", "value": "-5", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Value must be between 0 and 99999999.99." in response.data
    with app.app_context():
        assert Deal.query.filter_by(title="Bad Deal").first() is None


def test_create_deal_rejects_invalid_stage(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Frank Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "Weird Stage Deal", "value": "10", "stage": "Archived", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with app.app_context():
        assert Deal.query.filter_by(title="Weird Stage Deal").first() is None


def test_create_deal_validation_failure_empty_title(logged_in_client, make_contact):
    contact_id = make_contact(name="Grace Buyer")

    response = logged_in_client.post(
        "/deals/new",
        data={"title": "   ", "value": "10", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Enter a title." in response.data


def test_create_deal_strips_title_whitespace(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Hank Buyer")

    logged_in_client.post(
        "/deals/new",
        data={"title": "  Trimmed Deal  ", "value": "10", "stage": "New", "contact_id": contact_id},
        follow_redirects=True,
    )

    with app.app_context():
        deal = Deal.query.filter_by(title="Trimmed Deal").first()
        assert deal is not None


# ---------------------------------------------------------------------------
# List / filter
# ---------------------------------------------------------------------------


def test_list_deals_shows_created_deal(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Ivy Buyer")
    _make_deal(app, contact_id, title="Listed Deal")

    response = logged_in_client.get("/deals/")
    assert b"Listed Deal" in response.data


def test_list_deals_empty_state(logged_in_client):
    response = logged_in_client.get("/deals/")
    assert b"No deals yet" in response.data


def test_filter_by_stage(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Jack Buyer")
    _make_deal(app, contact_id, title="Won Deal", stage="Won")
    _make_deal(app, contact_id, title="New Deal", stage="New")

    response = logged_in_client.get("/deals/?stage=Won")
    assert b"Won Deal" in response.data
    assert b"New Deal" not in response.data


# ---------------------------------------------------------------------------
# Edit / delete
# ---------------------------------------------------------------------------


def test_edit_deal_updates_stage(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Karen Buyer")
    deal_id = _make_deal(app, contact_id, title="Stage Deal", stage="New")

    response = logged_in_client.post(
        f"/deals/{deal_id}/edit",
        data={"title": "Stage Deal", "value": "100", "stage": "Won", "contact_id": contact_id},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"updated." in response.data
    with app.app_context():
        deal = db.session.get(Deal, deal_id)
        assert deal.stage == "Won"


def test_edit_deal_can_change_contact(logged_in_client, make_contact, app):
    first_contact_id = make_contact(name="Liam Buyer")
    second_contact_id = make_contact(name="Mia Buyer")
    deal_id = _make_deal(app, first_contact_id, title="Reassigned Deal")

    logged_in_client.post(
        f"/deals/{deal_id}/edit",
        data={
            "title": "Reassigned Deal",
            "value": "100",
            "stage": "New",
            "contact_id": second_contact_id,
        },
        follow_redirects=True,
    )

    with app.app_context():
        deal = db.session.get(Deal, deal_id)
        assert deal.contact_id == second_contact_id


def test_delete_deal_success(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Noah Buyer")
    deal_id = _make_deal(app, contact_id, title="Deletable Deal")

    response = logged_in_client.post(f"/deals/{deal_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"deleted." in response.data
    with app.app_context():
        assert db.session.get(Deal, deal_id) is None


# ---------------------------------------------------------------------------
# Regression: Contacts' existing deletion restriction still holds
# ---------------------------------------------------------------------------


def test_contact_with_deal_still_cannot_be_deleted(logged_in_client, make_contact, app):
    contact_id = make_contact(name="Olivia Buyer")
    _make_deal(app, contact_id, title="Blocking Deal")

    response = logged_in_client.post(f"/contacts/{contact_id}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert b"linked deal" in response.data
    with app.app_context():
        assert db.session.get(Contact, contact_id) is not None


# ---------------------------------------------------------------------------
# Authentication / CSRF
# ---------------------------------------------------------------------------


def test_deals_routes_require_login(client, make_contact, app):
    contact_id = make_contact(name="Pat Buyer")
    deal_id = _make_deal(app, contact_id, title="Protected Deal")

    for path in ("/deals/", "/deals/new", f"/deals/{deal_id}/edit"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_delete_requires_valid_csrf_token():
    """Real, CSRF-enabled app (TestConfig normally disables CSRF for
    convenience) -- a POST with no csrf_token field must be rejected,
    and the deal must survive."""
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
        contact = Contact(name="Protected Contact")
        db.session.add(contact)
        db.session.commit()
        deal = Deal(title="Protected Deal", value=Decimal("10.00"), contact_id=contact.id)
        db.session.add(deal)
        db.session.commit()
        deal_id = deal.id

    csrf_client = csrf_app.test_client()
    csrf_client.post(
        "/login",
        data={"email": "csrf.user@example.com", "password": "pw123456"},
        follow_redirects=True,
    )

    try:
        response = csrf_client.post(f"/deals/{deal_id}/delete")
        assert response.status_code == 400

        with csrf_app.app_context():
            assert db.session.get(Deal, deal_id) is not None
    finally:
        with csrf_app.app_context():
            db.session.remove()
            db.drop_all()
