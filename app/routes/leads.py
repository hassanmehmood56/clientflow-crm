"""
Leads blueprint: list/search/filter, create, edit, delete, and convert
to a Contact.

Conversion safety (M3 design review, PROJECT_TRACKER.md / CLAUDE.md):
- Duplicate conversion is prevented by a CONDITIONAL DATABASE UPDATE
  (`UPDATE leads SET converted_contact_id = :id WHERE id = :lead_id
  AND converted_contact_id IS NULL`), not by checking lead.is_converted
  in Python first. A plain "check, then write" would leave a race
  window between the check and the write where a second request (two
  browser tabs, a resubmitted form, or a genuinely concurrent request)
  could slip through and create a second Contact for the same lead.
  The conditional UPDATE's row count is the single source of truth:
  if it updates 0 rows, the lead was already converted (by this same
  request being resubmitted, or by another request that won the
  race), and everything -- including the Contact row just created --
  is rolled back. This is plain, portable SQL (no dialect-specific
  locking syntax), so it behaves identically on SQLite and PostgreSQL.
- lead.is_converted (on the model) is used only for *display*
  purposes elsewhere (e.g. showing a "Converted" badge) -- it is not
  part of the enforcement mechanism here.
- The lead's name is captured into a plain Python variable before any
  operation that might roll back, because db.session.rollback()
  expires every object in the session; reading an expired object's
  attribute afterward would trigger a fresh (and in this case
  pointless, or even failing) query against a session we are about to
  redirect away from.
- Both IntegrityError and OperationalError are caught around the
  conversion's database work. OperationalError covers e.g. SQLite's
  "database is locked" under concurrent writes -- a real possibility
  here precisely because this route is guarding against concurrent
  conversion attempts. Either way, db.session.rollback() runs before
  any further database operation, and the user only ever sees a
  friendly message, never a raw exception.
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError, OperationalError

from app.extensions import db
from app.forms import LeadForm
from app.models import Contact, Lead
from app.utils import normalize_email

leads_bp = Blueprint("leads", __name__, url_prefix="/leads")


def _apply_form_to_lead(form, lead):
    """Copies validated form data onto a Lead.

    Same normalization pattern as Contacts' _apply_form_to_contact:
    WTForms' filters already stripped whitespace, so this only needs
    to turn an empty optional field into None and lowercase the email.
    priority/status come straight from the SelectField -- WTForms has
    already rejected any value outside LEAD_PRIORITIES/LEAD_STATUSES
    before this function is ever called.
    """
    lead.name = form.name.data
    lead.email = normalize_email(form.email.data) or None
    lead.phone = form.phone.data or None
    lead.company = form.company.data or None
    lead.source = form.source.data or None
    lead.priority = form.priority.data
    lead.status = form.status.data
    lead.notes = form.notes.data or None
    return lead


@leads_bp.route("/")
@login_required
def list_leads():
    query_text = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    priority_filter = request.args.get("priority", "").strip()

    leads_query = Lead.query
    if query_text:
        like = f"%{query_text}%"
        leads_query = leads_query.filter(
            db.or_(Lead.name.ilike(like), Lead.company.ilike(like))
        )
    if status_filter:
        leads_query = leads_query.filter(Lead.status == status_filter)
    if priority_filter:
        leads_query = leads_query.filter(Lead.priority == priority_filter)

    leads = leads_query.order_by(Lead.name).all()
    return render_template(
        "leads/list.html",
        leads=leads,
        query_text=query_text,
        status_filter=status_filter,
        priority_filter=priority_filter,
    )


@leads_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_lead():
    form = LeadForm()
    if form.validate_on_submit():
        lead = _apply_form_to_lead(form, Lead())
        db.session.add(lead)
        db.session.commit()
        flash(f"Lead '{lead.name}' created.", "success")
        return redirect(url_for("leads.list_leads"))
    return render_template("leads/form.html", form=form, lead=None)


@leads_bp.route("/<int:lead_id>/edit", methods=["GET", "POST"])
@login_required
def edit_lead(lead_id):
    lead = Lead.query.get_or_404(lead_id)
    form = LeadForm(obj=lead)
    if form.validate_on_submit():
        _apply_form_to_lead(form, lead)
        db.session.commit()
        flash(f"Lead '{lead.name}' updated.", "success")
        return redirect(url_for("leads.list_leads"))
    return render_template("leads/form.html", form=form, lead=lead)


@leads_bp.route("/<int:lead_id>/delete", methods=["POST"])
@login_required
def delete_lead(lead_id):
    lead = Lead.query.get_or_404(lead_id)
    lead_name = lead.name

    # Nothing references leads.id as a foreign key, so deleting a lead
    # -- converted or not -- is never blocked by another relationship
    # (unlike deleting a Contact). This try/except is defense-in-depth
    # against a database-level failure (e.g. a lock), not a business
    # rule check.
    try:
        db.session.delete(lead)
        db.session.commit()
    except (IntegrityError, OperationalError):
        db.session.rollback()
        flash(
            f"Could not delete lead '{lead_name}' due to a database error. "
            "Please try again.",
            "danger",
        )
        return redirect(url_for("leads.list_leads"))

    flash(f"Lead '{lead_name}' deleted.", "success")
    return redirect(url_for("leads.list_leads"))


@leads_bp.route("/<int:lead_id>/convert", methods=["POST"])
@login_required
def convert_lead(lead_id):
    lead = Lead.query.get_or_404(lead_id)
    # Captured now, before anything that could roll back and expire
    # this object -- see the module docstring.
    lead_name = lead.name

    try:
        new_contact = Contact(
            name=lead.name,
            email=lead.email,
            phone=lead.phone,
            company=lead.company,
            notes=lead.notes,
        )
        db.session.add(new_contact)
        db.session.flush()  # assigns new_contact.id without committing yet

        rows_updated = (
            Lead.query.filter(Lead.id == lead.id, Lead.converted_contact_id.is_(None))
            .update({"converted_contact_id": new_contact.id}, synchronize_session=False)
        )

        if rows_updated == 0:
            # Already converted (resubmission, or a concurrent request
            # won the race). Roll back everything, including the
            # Contact row just flushed, so no orphan contact survives
            # and the lead is not left partially updated.
            db.session.rollback()
            flash(f"Lead '{lead_name}' has already been converted.", "danger")
            return redirect(url_for("leads.list_leads"))

        db.session.commit()
    except (IntegrityError, OperationalError):
        db.session.rollback()
        flash(
            f"Could not convert lead '{lead_name}' due to a database error. "
            "Please try again.",
            "danger",
        )
        return redirect(url_for("leads.list_leads"))

    flash(f"Lead '{lead_name}' converted to a new contact.", "success")
    return redirect(url_for("leads.list_leads"))
