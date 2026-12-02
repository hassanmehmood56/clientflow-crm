"""
Contacts blueprint: list/search, create, edit (with linked records
shown read-only), and delete.

Deletion safety (M2 design review, PROJECT_TRACKER.md):
- Blocked if any Deal references this contact. The database already
  enforces this (deals.contact_id is NOT NULL with ON DELETE
  RESTRICT) -- this route checks first so the user sees a friendly
  message instead of a raw database error.
- Blocked if any converted Lead references this contact via
  converted_contact_id (same RESTRICT pattern at the DB level, same
  reasoning: without this, a converted lead could be converted a
  second time after its contact disappeared).
- Allowed when only Activities are linked -- those rows survive with
  contact_id set to NULL (ON DELETE SET NULL), which the database
  applies directly (Contact.activities uses passive_deletes=True).
- The delete itself is also wrapped in a try/except for
  IntegrityError as defense-in-depth against a rare race between the
  pre-check above and the commit (e.g. two browser tabs touching the
  same contact at once). db.session.rollback() is called before
  anything else happens on that path, and the user only ever sees a
  friendly message, never a raw database exception.
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.forms import ContactForm
from app.models import Contact, Deal, Lead
from app.utils import normalize_email

contacts_bp = Blueprint("contacts", __name__, url_prefix="/contacts")


def _apply_form_to_contact(form, contact):
    """Copies validated form data onto a Contact.

    WTForms' filters (app/forms.py) already stripped whitespace from
    every field before validation ran, so the only normalization left
    here is: turn an empty optional field into None (so the database
    stores NULL, not an empty string) and lowercase the email via the
    same shared helper the login form uses.
    """
    contact.name = form.name.data
    contact.email = normalize_email(form.email.data) or None
    contact.phone = form.phone.data or None
    contact.company = form.company.data or None
    contact.notes = form.notes.data or None
    return contact


@contacts_bp.route("/")
@login_required
def list_contacts():
    query_text = request.args.get("q", "").strip()

    contacts_query = Contact.query
    if query_text:
        like = f"%{query_text}%"
        contacts_query = contacts_query.filter(
            db.or_(Contact.name.ilike(like), Contact.company.ilike(like))
        )

    contacts = contacts_query.order_by(Contact.name).all()
    return render_template("contacts/list.html", contacts=contacts, query_text=query_text)


@contacts_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_contact():
    form = ContactForm()
    if form.validate_on_submit():
        contact = _apply_form_to_contact(form, Contact())
        db.session.add(contact)
        db.session.commit()
        flash(f"Contact '{contact.name}' created.", "success")
        return redirect(url_for("contacts.list_contacts"))
    return render_template("contacts/form.html", form=form, contact=None)


@contacts_bp.route("/<int:contact_id>/edit", methods=["GET", "POST"])
@login_required
def edit_contact(contact_id):
    contact = Contact.query.get_or_404(contact_id)
    form = ContactForm(obj=contact)
    if form.validate_on_submit():
        _apply_form_to_contact(form, contact)
        db.session.commit()
        flash(f"Contact '{contact.name}' updated.", "success")
        return redirect(url_for("contacts.list_contacts"))
    return render_template("contacts/form.html", form=form, contact=contact)


@contacts_bp.route("/<int:contact_id>/delete", methods=["POST"])
@login_required
def delete_contact(contact_id):
    contact = Contact.query.get_or_404(contact_id)

    blocking_deals = Deal.query.filter_by(contact_id=contact.id).count()
    blocking_leads = Lead.query.filter_by(converted_contact_id=contact.id).count()

    if blocking_deals or blocking_leads:
        reasons = []
        if blocking_deals:
            reasons.append(f"{blocking_deals} linked deal(s)")
        if blocking_leads:
            reasons.append(f"{blocking_leads} converted lead(s)")
        flash(
            f"Cannot delete '{contact.name}': it has " + " and ".join(reasons) + ".",
            "danger",
        )
        return redirect(url_for("contacts.list_contacts"))

    try:
        db.session.delete(contact)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(
            f"Cannot delete '{contact.name}': it is still linked to other records.",
            "danger",
        )
        return redirect(url_for("contacts.list_contacts"))

    flash(f"Contact '{contact.name}' deleted.", "success")
    return redirect(url_for("contacts.list_contacts"))
