"""
SQLAlchemy models for ClientFlow CRM.

Five tables, matching the schema approved in PROJECT_TRACKER.md section 6
(Task 1.5), as refined during the Task 2.x models design review:
Users, Contacts, Leads, Deals, Activities.

Design notes (see PROJECT_TRACKER.md decisions log for the full review):
- created_at/updated_at use Python-side defaults (not DB-side NOW()) so
  behavior is identical on SQLite and future PostgreSQL (PORT-1).
- stage/status/priority/type are plain strings guarded by CheckConstraint,
  not a native Enum type -- enforced by both SQLite and PostgreSQL, and
  easier to change later than an ALTER TYPE migration would be.
- "Lead converted" is derived from converted_contact_id being non-null
  (see Lead.is_converted) rather than a separate status value, to avoid
  two sources of truth that could disagree.
"""

from datetime import datetime, timezone

from flask_login import UserMixin

from app.extensions import db, login_manager


def _utcnow():
    """Python-side timestamp default, used instead of a DB-side NOW()
    so dev (SQLite) and production (Azure) behave identically."""
    return datetime.now(timezone.utc)


# Shared choice lists -- the single source of truth for both each
# model's CheckConstraint below and (starting in the Contacts/Leads/
# Deals/Activities milestones) each form's SelectField choices, so a
# form and its database constraint can never silently drift apart.
LEAD_PRIORITIES = ("Low", "Medium", "High")
LEAD_STATUSES = ("New", "Contacted", "Qualified", "Lost")
DEAL_STAGES = ("New", "Qualified", "Proposal", "Won", "Lost")
ACTIVITY_TYPES = ("call", "meeting", "task", "note")
ACTIVITY_STATUSES = ("Pending", "Complete")


def _in_list_sql(column, values):
    """Builds a `column IN ('a', 'b', ...)` CheckConstraint expression
    from one of the tuples above, instead of writing the same list out
    twice by hand."""
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


class User(UserMixin, db.Model):
    """UserMixin supplies the four properties/methods Flask-Login
    requires (is_authenticated, is_active, is_anonymous, get_id()) --
    no extra column is needed: is_active defaults to always True,
    which matches our locked scope (no account-disabling feature)."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=_utcnow, nullable=False)

    def __repr__(self):
        return f"<User {self.email!r}>"


@login_manager.user_loader
def load_user(user_id):
    """Tells Flask-Login how to turn the id stored in the session
    cookie back into a real User object on each request. user_id
    arrives as a string (that's how Flask-Login stores it), so it is
    converted before the primary-key lookup."""
    return db.session.get(User, int(user_id))


class Contact(db.Model):
    __tablename__ = "contacts"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, index=True)
    email = db.Column(db.String(255))
    phone = db.Column(db.String(30))
    company = db.Column(db.String(120), index=True)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=_utcnow, nullable=False)
    # Added during the Task 2.x models design review (approved): Contacts
    # did not have updated_at in the original Task 1.5 schema.
    updated_at = db.Column(db.DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    # passive_deletes=True: let the database apply the ON DELETE rule
    # declared on each child's foreign key (RESTRICT / SET NULL) instead
    # of SQLAlchemy trying to manage it in Python.
    deals = db.relationship("Deal", back_populates="contact", passive_deletes=True)
    activities = db.relationship(
        "Activity", back_populates="contact", passive_deletes=True
    )

    def __repr__(self):
        return f"<Contact {self.name!r}>"


class Lead(db.Model):
    __tablename__ = "leads"
    __table_args__ = (
        db.CheckConstraint(_in_list_sql("priority", LEAD_PRIORITIES), name="ck_leads_priority"),
        db.CheckConstraint(_in_list_sql("status", LEAD_STATUSES), name="ck_leads_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255))
    phone = db.Column(db.String(30))
    company = db.Column(db.String(120))
    source = db.Column(db.String(50))
    priority = db.Column(db.String(20), nullable=False, default="Medium")
    status = db.Column(db.String(20), nullable=False, default="New")
    notes = db.Column(db.Text)
    # ON DELETE RESTRICT (approved): a Contact that originated from a
    # converted Lead can never be deleted. Without this, deleting that
    # Contact would set this column back to NULL, making the Lead look
    # un-converted again and allowing a second, duplicate conversion.
    converted_contact_id = db.Column(
        db.Integer,
        db.ForeignKey("contacts.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    created_at = db.Column(db.DateTime, default=_utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    converted_contact = db.relationship("Contact")

    @property
    def is_converted(self):
        """True once this lead has been converted into a contact.
        Derived from converted_contact_id rather than a separate status
        value, so there is exactly one source of truth."""
        return self.converted_contact_id is not None

    def __repr__(self):
        return f"<Lead {self.name!r}>"


class Deal(db.Model):
    __tablename__ = "deals"
    __table_args__ = (
        db.CheckConstraint("value >= 0", name="ck_deals_value_nonnegative"),
        db.CheckConstraint(_in_list_sql("stage", DEAL_STAGES), name="ck_deals_stage"),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    value = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    stage = db.Column(db.String(20), nullable=False, default="New")
    # ON DELETE RESTRICT (locked, Task 1.5): a Contact with linked Deals
    # cannot be deleted. The app should also pre-check this and show a
    # friendly message, rather than letting a raw database error surface.
    contact_id = db.Column(
        db.Integer,
        db.ForeignKey("contacts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    created_at = db.Column(db.DateTime, default=_utcnow, nullable=False)

    contact = db.relationship("Contact", back_populates="deals")

    def __repr__(self):
        return f"<Deal {self.title!r}>"


class Activity(db.Model):
    __tablename__ = "activities"
    __table_args__ = (
        db.CheckConstraint(_in_list_sql("type", ACTIVITY_TYPES), name="ck_activities_type"),
        db.CheckConstraint(_in_list_sql("status", ACTIVITY_STATUSES), name="ck_activities_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20), nullable=False)
    # Made required during M5 (Activities Management): the original
    # Task 1.5 schema left this nullable, but the approved field spec
    # requires a title. Safe to enforce now -- confirmed zero existing
    # Activity rows in the real database before this change, so no
    # backfill or data loss is involved (see the M5 migration review).
    title = db.Column(db.String(150), nullable=False)
    due_date = db.Column(db.Date, index=True)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    # ON DELETE SET NULL (locked, Task 1.5): deleting a Contact preserves
    # the Activity record but clears the link.
    contact_id = db.Column(
        db.Integer,
        db.ForeignKey("contacts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at = db.Column(db.DateTime, default=_utcnow, nullable=False)

    contact = db.relationship("Contact", back_populates="activities")

    def __repr__(self):
        return f"<Activity {self.type} {self.title!r}>"
