"""
Deals blueprint: list/filter, create, edit, and delete.

Contact selection (M4 design review, PROJECT_TRACKER.md / CLAUDE.md):
- deals.contact_id is NOT NULL, so every deal must point at an
  existing contact. Unlike stage/priority/status, the set of valid
  contacts cannot be known when DealForm is defined -- it depends on
  what rows currently exist in the database. _contact_choices() is
  called fresh on every GET and POST, for both create and edit,
  before the form is validated, so a submitted contact_id is always
  checked against contacts that exist RIGHT NOW. If a contact were
  deleted between page load and form submission, it simply would not
  be in this fresh list, and WTForms' own SelectField validation
  rejects the stale id automatically -- no extra race-handling code
  needed.
- Creating a deal with zero contacts in the database is impossible
  (the NOT NULL column has nothing valid to point at), so new_deal
  checks for this up front and redirects to "add a contact first"
  instead of rendering a broken, empty dropdown.
- Editing an existing deal can never actually hit "zero contacts":
  this deal's own contact cannot have been deleted while this deal
  exists (ON DELETE RESTRICT on deals.contact_id), so Contact.query
  always returns at least that one row. edit_deal still guards this
  case defensively, so an edit can never be submitted with no valid
  contact to choose -- "never permit an invalid or missing contact
  association" holds even under an assumption that turns out to be
  wrong.

Value precision (found during this milestone's implementation):
- WTForms' DecimalField(places=2) only affects how a value is
  *displayed* when the field is re-rendered; it does not round or
  reject extra precision on input. "1250.567" is accepted as
  Decimal("1250.567") by the form. PostgreSQL rounds a value to a
  NUMERIC(10, 2) column's declared scale automatically on insert;
  SQLite does not enforce this at all and would store the extra
  digits as-is. Left alone, the same input would produce different
  stored values depending on which database is behind the app --
  exactly the kind of SQLite/PostgreSQL compatibility gap the
  project's database review already flagged elsewhere. _apply_form_to_deal
  explicitly rounds to 2 decimal places (ROUND_HALF_UP) before saving,
  so both databases store and display the identical value.
- A genuine overflow (more than 8 digits before the decimal point,
  e.g. 123456789.00) is now rejected by DealForm's own NumberRange
  upper bound (app/forms.py) before it ever reaches the database, on
  both SQLite and PostgreSQL alike. DataError is still caught here,
  in new_deal and edit_deal, as a defensive backstop -- PostgreSQL
  raises exactly this exception for a NUMERIC column overflow, and it
  is NOT a subclass of IntegrityError or OperationalError (confirmed
  via SQLAlchemy's own exception hierarchy), so it would otherwise
  slip past the existing except clause as an unhandled exception.

Database error handling:
- The create/edit/delete paths that touch the database are wrapped
  so IntegrityError/OperationalError (and, for create/edit,
  DataError) triggers db.session.rollback() before any further
  database operation, and the user only ever sees a friendly
  message.
"""

from decimal import ROUND_HALF_UP, Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import DataError, IntegrityError, OperationalError

from app.extensions import db
from app.forms import DealForm
from app.models import Contact, Deal

deals_bp = Blueprint("deals", __name__, url_prefix="/deals")

_TWO_PLACES = Decimal("0.01")


def _contact_choices():
    """Fresh (id, name) pairs for every contact, queried right now --
    see the module docstring for why this must never be cached or
    computed once at import time."""
    return [(c.id, c.name) for c in Contact.query.order_by(Contact.name).all()]


def _apply_form_to_deal(form, deal):
    deal.title = form.title.data
    deal.value = form.value.data.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
    deal.stage = form.stage.data
    deal.contact_id = form.contact_id.data
    return deal


@deals_bp.route("/")
@login_required
def list_deals():
    stage_filter = request.args.get("stage", "").strip()

    deals_query = Deal.query
    if stage_filter:
        deals_query = deals_query.filter(Deal.stage == stage_filter)

    deals = deals_query.order_by(Deal.title).all()
    return render_template("deals/list.html", deals=deals, stage_filter=stage_filter)


@deals_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_deal():
    choices = _contact_choices()
    if not choices:
        flash("Add a contact before creating a deal.", "warning")
        return redirect(url_for("contacts.new_contact"))

    form = DealForm()
    form.contact_id.choices = choices

    if form.validate_on_submit():
        try:
            deal = _apply_form_to_deal(form, Deal())
            db.session.add(deal)
            db.session.commit()
        except (IntegrityError, OperationalError, DataError):
            db.session.rollback()
            flash(
                "Could not create the deal due to a database error. "
                "Please try again.",
                "danger",
            )
            return render_template("deals/form.html", form=form, deal=None)

        flash(f"Deal '{deal.title}' created.", "success")
        return redirect(url_for("deals.list_deals"))

    return render_template("deals/form.html", form=form, deal=None)


@deals_bp.route("/<int:deal_id>/edit", methods=["GET", "POST"])
@login_required
def edit_deal(deal_id):
    deal = Deal.query.get_or_404(deal_id)

    choices = _contact_choices()
    if not choices:
        # Should be unreachable: this deal's own contact cannot have
        # been deleted while this deal exists (ON DELETE RESTRICT).
        # Guarded anyway, per "never permit an invalid or missing
        # contact association."
        flash(
            "No contacts are available, so this deal cannot be edited "
            "right now. Add a contact first.",
            "danger",
        )
        return redirect(url_for("deals.list_deals"))

    form = DealForm(obj=deal)
    form.contact_id.choices = choices

    if form.validate_on_submit():
        try:
            _apply_form_to_deal(form, deal)
            db.session.commit()
        except (IntegrityError, OperationalError, DataError):
            db.session.rollback()
            flash(
                "Could not update the deal due to a database error. "
                "Please try again.",
                "danger",
            )
            return render_template("deals/form.html", form=form, deal=deal)

        flash(f"Deal '{deal.title}' updated.", "success")
        return redirect(url_for("deals.list_deals"))

    return render_template("deals/form.html", form=form, deal=deal)


@deals_bp.route("/<int:deal_id>/delete", methods=["POST"])
@login_required
def delete_deal(deal_id):
    deal = Deal.query.get_or_404(deal_id)
    deal_title = deal.title

    try:
        db.session.delete(deal)
        db.session.commit()
    except (IntegrityError, OperationalError):
        db.session.rollback()
        flash(
            f"Could not delete deal '{deal_title}' due to a database error. "
            "Please try again.",
            "danger",
        )
        return redirect(url_for("deals.list_deals"))

    flash(f"Deal '{deal_title}' deleted.", "success")
    return redirect(url_for("deals.list_deals"))
