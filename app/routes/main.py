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
- due_date is a plain Date column (no timezone component), compared
  against app.utils.local_today(): today's date in APP_TIMEZONE
  (Asia/Karachi), so the result does not depend on the server's or
  container's own time zone. The Activities list uses the same helper.

Deal stage distribution (UI redesign addition):
- deal_stage_counts is a plain {stage: count} dict, one real
  Deal.query.filter(...).count() per entry in the existing
  DEAL_STAGES tuple -- no new table, column, or business rule, just
  an additional read-only aggregation of data already on the Deal
  model, for the dashboard's stage-distribution display. Order
  matches DEAL_STAGES so the template can iterate it directly.
"""

from decimal import Decimal

from flask import Blueprint, render_template
from flask_login import login_required

from app.models import (
    ACTIVITY_STATUSES,
    ACTIVITY_TYPES,
    Activity,
    Contact,
    Deal,
    DEAL_STAGES,
    LEAD_STATUSES,
    Lead,
)
from app.utils import local_today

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
    today = local_today()

    total_contacts = Contact.query.count()
    total_leads = Lead.query.count()
    total_deals = Deal.query.count()
    active_deals = Deal.query.filter(Deal.stage.in_(_ACTIVE_DEAL_STAGES)).count()

    open_pipeline_value = _sum_deal_values(_ACTIVE_DEAL_STAGES)
    won_deal_value = _sum_deal_values(("Won",))

    deal_stage_counts = {
        stage: Deal.query.filter(Deal.stage == stage).count() for stage in DEAL_STAGES
    }

    # Read-only aggregations for the dashboard charts. Every value is a
    # real count/sum over existing columns -- no history is implied, so
    # the charts show current composition, never a trend.
    deal_stage_values = {stage: _sum_deal_values((stage,)) for stage in DEAL_STAGES}
    lead_status_counts = {
        status: Lead.query.filter(Lead.status == status).count() for status in LEAD_STATUSES
    }
    converted_leads = Lead.query.filter(Lead.converted_contact_id.isnot(None)).count()
    activity_status_counts = {
        status: Activity.query.filter(Activity.status == status).count()
        for status in ACTIVITY_STATUSES
    }
    activity_type_counts = {
        kind: Activity.query.filter(Activity.type == kind).count() for kind in ACTIVITY_TYPES
    }
    pending_with_due = Activity.query.filter(
        Activity.status == "Pending", Activity.due_date.isnot(None)
    )
    overdue_count = pending_with_due.filter(Activity.due_date < today).count()
    upcoming_count = pending_with_due.filter(Activity.due_date >= today).count()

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
        deal_stage_values=deal_stage_values,
        lead_status_counts=lead_status_counts,
        converted_leads=converted_leads,
        activity_status_counts=activity_status_counts,
        activity_type_counts=activity_type_counts,
        overdue_count=overdue_count,
        upcoming_count=upcoming_count,
        recent_leads=recent_leads,
        recent_deals=recent_deals,
        recent_activities=recent_activities,
        overdue_activities=overdue_activities,
        upcoming_activities=upcoming_activities,
    )
