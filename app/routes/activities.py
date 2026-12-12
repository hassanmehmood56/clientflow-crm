"""
Activities blueprint: list/filter, create, edit, and delete.

Optional contact selection (M5 design review, PROJECT_TRACKER.md / CLAUDE.md):
- Unlike Deal.contact_id (required), Activity.contact_id is nullable
  -- an activity can exist with no linked contact at all. WTForms'
  SelectField(coerce=int) has no built-in way to represent "nothing
  selected" alongside a coerce function, so 0 is used as a sentinel
  value meaning "no contact", added as the first choice ahead of the
  real contacts. _apply_form_to_activity converts 0 back to None
  before saving -- the database never sees the sentinel.
- Same live-query safety as Deals: _contact_choices() is called fresh
  on every GET and POST, for both create and edit, before validating,
  so a submitted contact_id (including a stale/deleted one) is always
  checked against contacts that exist RIGHT NOW. Unlike Deals, there
  is no "zero contacts exist" edge case to guard against here --
  Activities can always be created with no contact at all, so the
  sentinel choice alone keeps the dropdown valid even when the
  contacts table is completely empty.

Contact deletion (already implemented, not new in this milestone):
- Contact.activities uses passive_deletes=True and
  activities.contact_id has ON DELETE SET NULL, both already in
  app/models.py from Task 1.5. Deleting a contact already preserves
  its activities and clears their contact_id -- proven at the ORM
  level by tests/test_contacts.py::test_delete_contact_allowed_with_only_activities.
  This module adds no new code for that behavior; its own test suite
  only re-confirms it through the real activities routes.

Database error handling:
- The create/edit/delete paths that touch the database are wrapped so
  IntegrityError/OperationalError triggers db.session.rollback()
  before any further database operation, and the user only ever sees
  a friendly message. There is no Decimal/Numeric field here, so
  DataError is not relevant (unlike Deals.value).

Overdue row highlighting (UI refinement correction):
- list_activities() passes app.utils.local_today() (today's date in
  APP_TIMEZONE, Asia/Karachi) to the template as `today`, and the template decides per row (Pending, has a
  due_date, due_date < today) whether to highlight it as overdue --
  the same local-date comparison app/routes/main.py already uses for
  the Dashboard's Overdue Activities list. This replaces an earlier
  client-side JS check that used the browser's UTC date and could
  disagree with the Dashboard for some viewers/hours.
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError, OperationalError

from app.extensions import db
from app.forms import ActivityForm
from app.models import Activity, Contact
from app.utils import local_today

activities_bp = Blueprint("activities", __name__, url_prefix="/activities")

_NO_CONTACT_CHOICE = (0, "— None —")


def _contact_choices():
    """Fresh (id, name) pairs for every contact, queried right now,
    with the "no contact" sentinel prepended -- see the module
    docstring for why this must never be cached or computed once at
    import time."""
    return [_NO_CONTACT_CHOICE] + [
        (c.id, c.name) for c in Contact.query.order_by(Contact.name).all()
    ]


def _apply_form_to_activity(form, activity):
    activity.type = form.type.data
    activity.title = form.title.data
    activity.due_date = form.due_date.data
    activity.status = form.status.data
    activity.contact_id = form.contact_id.data or None
    return activity


@activities_bp.route("/")
@login_required
def list_activities():
    status_filter = request.args.get("status", "").strip()
    type_filter = request.args.get("type", "").strip()

    activities_query = Activity.query
    if status_filter:
        activities_query = activities_query.filter(Activity.status == status_filter)
    if type_filter:
        activities_query = activities_query.filter(Activity.type == type_filter)

    activities = activities_query.order_by(Activity.created_at.desc()).all()
    return render_template(
        "activities/list.html",
        activities=activities,
        status_filter=status_filter,
        type_filter=type_filter,
        today=local_today(),
    )


@activities_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_activity():
    form = ActivityForm()
    form.contact_id.choices = _contact_choices()

    if form.validate_on_submit():
        try:
            activity = _apply_form_to_activity(form, Activity())
            db.session.add(activity)
            db.session.commit()
        except (IntegrityError, OperationalError):
            db.session.rollback()
            flash(
                "Could not create the activity due to a database error. "
                "Please try again.",
                "danger",
            )
            return render_template("activities/form.html", form=form, activity=None)

        flash(f"Activity '{activity.title}' created.", "success")
        return redirect(url_for("activities.list_activities"))

    return render_template("activities/form.html", form=form, activity=None)


@activities_bp.route("/<int:activity_id>/edit", methods=["GET", "POST"])
@login_required
def edit_activity(activity_id):
    activity = Activity.query.get_or_404(activity_id)

    form = ActivityForm(obj=activity)
    form.contact_id.choices = _contact_choices()
    if request.method == "GET":
        # obj= leaves contact_id.data as None when the activity has no
        # contact, but the field's own sentinel for "no contact" is 0,
        # not None -- set it explicitly so the "— None —" option is
        # the one actually pre-selected on the page.
        form.contact_id.data = activity.contact_id or 0

    if form.validate_on_submit():
        try:
            _apply_form_to_activity(form, activity)
            db.session.commit()
        except (IntegrityError, OperationalError):
            db.session.rollback()
            flash(
                "Could not update the activity due to a database error. "
                "Please try again.",
                "danger",
            )
            return render_template("activities/form.html", form=form, activity=activity)

        flash(f"Activity '{activity.title}' updated.", "success")
        return redirect(url_for("activities.list_activities"))

    return render_template("activities/form.html", form=form, activity=activity)


@activities_bp.route("/<int:activity_id>/delete", methods=["POST"])
@login_required
def delete_activity(activity_id):
    activity = Activity.query.get_or_404(activity_id)
    activity_title = activity.title

    try:
        db.session.delete(activity)
        db.session.commit()
    except (IntegrityError, OperationalError):
        db.session.rollback()
        flash(
            f"Could not delete activity '{activity_title}' due to a "
            "database error. Please try again.",
            "danger",
        )
        return redirect(url_for("activities.list_activities"))

    flash(f"Activity '{activity_title}' deleted.", "success")
    return redirect(url_for("activities.list_activities"))
