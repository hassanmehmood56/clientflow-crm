"""
Dashboard: the application's authenticated landing page.

Reuses the existing main_bp and "/" route (no new blueprint, per the
M6 design review) -- this rewrites what was previously a bare
placeholder ("Logged in as ...") into the real dashboard.

Financial aggregation (M6 design review, CLAUDE.md):
- Open Pipeline Value and Won Deal Value are summed in Python using
  Decimal, not a database-side SUM(). deals.value is Numeric(10, 2)
  and SQLAlchemy already returns each row's value as a real
  decimal.Decimal (asdecimal=True by default) -- summing those
  Decimal values directly with sum(values, Decimal("0")) keeps the
  arithmetic exact end to end and returns Decimal("0"), never None,
  when no deal matches, without depending on how a particular
  database driver happens to type a SUM() aggregate.
- Active deal stages (New, Qualified, Proposal) are defined here, not
  in app/models.py: this milestone is authorized to touch only the
  files listed in its scope, and the model's own DEAL_STAGES already
  covers every valid stage -- this is just the subset the dashboard
  treats as "active". Lost deals are deliberately excluded from both
  Open Pipeline Value and Won Deal Value.

Activity date rules:
- Overdue: status == "Pending" AND due_date is not null AND
  due_date < today.
- Upcoming: status == "Pending" AND due_date is not null AND
  due_date >= today.
  Completed activities and activities with no due_date fall into
  neither list: there is nothing to compare for a null due_date, and
  a Complete activity is not something still to chase.
- due_date is a plain Date column (no timezone component, same as
  everywhere else it's used in the app), so date.today() is the
  natural, dependency-free comparison -- no new convention
  introduced.

Deal stage distribution (UI redesign addition):
- deal_stage_counts is a plain {stage: count} dict, one real
  Deal.query.filter(...).count() per entry in the existing
  DEAL_STAGES tuple -- no new table, column, or business rule, just
  an additional read-only aggregation of data already on the Deal
  model, for the dashboard's stage-distribution display. Order
  matches DEAL_STAGES so the template can iterate it directly.
"""

from datetime import date
from decimal import Decimal

from flask import Blueprint, render_template
from flask_login import login_required

from app.models import Activity, Contact, Deal, DEAL_STAGES, Lead

main_bp = Blueprint("main", __name__)

_ACTIVE_DEAL_STAGES = ("New", "Qualified", "Proposal")


def _sum_deal_values(stages):
    """Decimal-safe sum of Deal.value for the given stages. Returns
    Decimal("0") (never None) when nothing matches."""
    deals = Deal.query.filter(Deal.stage.in_(stages)).all()
    return sum((deal.value for deal in deals), Decimal("0"))


@main_bp.route("/")
@login_required
def index():
    today = date.today()

    total_contacts = Contact.query.count()
    total_leads = Lead.query.count()
    total_deals = Deal.query.count()
    active_deals = Deal.query.filter(Deal.stage.in_(_ACTIVE_DEAL_STAGES)).count()

    open_pipeline_value = _sum_deal_values(_ACTIVE_DEAL_STAGES)
    won_deal_value = _sum_deal_values(("Won",))

    deal_stage_counts = {
        stage: Deal.query.filter(Deal.stage == stage).count() for stage in DEAL_STAGES
    }

    recent_leads = Lead.query.order_by(Lead.created_at.desc()).limit(5).all()
    recent_deals = Deal.query.order_by(Deal.created_at.desc()).limit(5).all()
    recent_activities = Activity.query.order_by(Activity.created_at.desc()).limit(5).all()

    overdue_activities = (
        Activity.query.filter(
            Activity.status == "Pending",
            Activity.due_date.isnot(None),
            Activity.due_date < today,
        )
        .order_by(Activity.due_date.asc())
        .limit(5)
        .all()
    )
    upcoming_activities = (
        Activity.query.filter(
            Activity.status == "Pending",
            Activity.due_date.isnot(None),
            Activity.due_date >= today,
        )
        .order_by(Activity.due_date.asc())
        .limit(5)
        .all()
    )

    return render_template(
        "main/index.html",
        today=today,
        total_contacts=total_contacts,
        total_leads=total_leads,
        total_deals=total_deals,
        active_deals=active_deals,
        open_pipeline_value=open_pipeline_value,
        won_deal_value=won_deal_value,
        deal_stage_counts=deal_stage_counts,
        recent_leads=recent_leads,
        recent_deals=recent_deals,
        recent_activities=recent_activities,
        overdue_activities=overdue_activities,
        upcoming_activities=upcoming_activities,
    )
