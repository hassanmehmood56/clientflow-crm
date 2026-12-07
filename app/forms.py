"""
WTForms form definitions.

Using Flask-WTF gives us two things for free on every form: automatic
CSRF protection (a hidden token that proves the submission really came
from our own page) and server-side validation with friendly per-field
error messages.
"""

from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    DecimalField,
    PasswordField,
    SelectChoice,
    SelectField,
    StringField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, InputRequired, Length, NumberRange, Optional

from app.models import ACTIVITY_STATUSES, ACTIVITY_TYPES, DEAL_STAGES, LEAD_PRIORITIES, LEAD_STATUSES


def _strip(value):
    """WTForms field filter: strips leading/trailing whitespace before
    validators run, so e.g. a name of "   " is correctly treated as
    empty by DataRequired, instead of passing because it has length 3.
    Applied to every text field below."""
    return value.strip() if isinstance(value, str) else value


class LoginForm(FlaskForm):
    email = StringField(
        "Email",
        validators=[DataRequired(message="Enter your email."), Email(message="Enter a valid email address.")],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(message="Enter your password."), Length(min=1, max=128)],
    )


class ContactForm(FlaskForm):
    name = StringField(
        "Name",
        filters=[_strip],
        validators=[DataRequired(message="Enter a name."), Length(max=120)],
    )
    email = StringField(
        "Email",
        filters=[_strip],
        validators=[
            Optional(),
            Email(message="Enter a valid email address."),
            Length(max=255),
        ],
    )
    phone = StringField("Phone", filters=[_strip], validators=[Optional(), Length(max=30)])
    company = StringField("Company", filters=[_strip], validators=[Optional(), Length(max=120)])
    notes = TextAreaField("Notes", filters=[_strip], validators=[Optional()])


class DealForm(FlaskForm):
    title = StringField(
        "Title",
        filters=[_strip],
        validators=[DataRequired(message="Enter a title."), Length(max=150)],
    )
    value = DecimalField(
        "Value",
        places=2,
        # InputRequired, not DataRequired: DataRequired treats a
        # parsed value of 0 as falsy (same as Python's bool(0)) and
        # would incorrectly reject a genuinely valid $0 deal as
        # "missing". InputRequired checks whether the field actually
        # received submitted input, not whether the resulting value
        # is truthy.
        #
        # max=Decimal("99999999.99") matches the largest value that
        # fits in the deals.value column, Numeric(10, 2) -- 10 total
        # significant digits, 2 after the decimal point, so at most 8
        # digits before it. Rejecting anything above that here, at
        # the form layer, means both SQLite and PostgreSQL behave
        # identically: SQLite does not enforce NUMERIC precision at
        # all (it would otherwise silently store an oversized value
        # in full), while PostgreSQL would raise a DataError on
        # insert. Catching it before either database ever sees it
        # avoids that divergence entirely.
        validators=[
            InputRequired(message="Enter a value."),
            NumberRange(
                min=Decimal("0"),
                max=Decimal("99999999.99"),
                message="Value must be between 0 and 99999999.99.",
            ),
        ],
    )
    stage = SelectField(
        "Stage",
        choices=DEAL_STAGES,
        default="New",
        validators=[DataRequired(message="Choose a stage.")],
    )
    # No choices= here -- contact_id's choices depend on which Contact
    # rows exist in the database right now, so they cannot be known at
    # class-definition time. app/routes/deals.py populates
    # form.contact_id.choices fresh on every request (GET and POST,
    # for both create and edit) before validating, so a submitted
    # value is always checked against the current set of contacts.
    contact_id = SelectField(
        "Contact",
        coerce=int,
        validators=[DataRequired(message="Choose a contact.")],
    )


class LeadForm(FlaskForm):
    name = StringField(
        "Name",
        filters=[_strip],
        validators=[DataRequired(message="Enter a name."), Length(max=120)],
    )
    email = StringField(
        "Email",
        filters=[_strip],
        validators=[
            Optional(),
            Email(message="Enter a valid email address."),
            Length(max=255),
        ],
    )
    phone = StringField("Phone", filters=[_strip], validators=[Optional(), Length(max=30)])
    company = StringField("Company", filters=[_strip], validators=[Optional(), Length(max=120)])
    source = StringField("Source", filters=[_strip], validators=[Optional(), Length(max=50)])
    # Explicit defaults (not "whichever option happens to be first" in the
    # choices list), built from the same LEAD_PRIORITIES/LEAD_STATUSES
    # tuples the database CheckConstraints use, so the form and the
    # database rule can never silently drift apart.
    priority = SelectField(
        "Priority",
        choices=LEAD_PRIORITIES,
        default="Medium",
        validators=[DataRequired(message="Choose a priority.")],
    )
    status = SelectField(
        "Status",
        choices=LEAD_STATUSES,
        default="New",
        validators=[DataRequired(message="Choose a status.")],
    )
    notes = TextAreaField("Notes", filters=[_strip], validators=[Optional()])


class ActivityForm(FlaskForm):
    # ACTIVITY_TYPES is stored/validated in lowercase (matching the
    # database CheckConstraint exactly), but displayed capitalized.
    # Label differs from value here, so the plain string-choices
    # pattern used by priority/status/stage above (where label ==
    # value) does not fit -- passing (value, label) tuples instead
    # would re-trigger the exact WTForms tuple-choices deprecation
    # warning fixed in the Leads/Deals milestones. SelectChoice is the
    # modern, non-deprecated way to give a value a different display
    # label.
    type = SelectField(
        "Type",
        choices=[SelectChoice(value=value, label=value.capitalize()) for value in ACTIVITY_TYPES],
        validators=[DataRequired(message="Choose a type.")],
    )
    title = StringField(
        "Title",
        filters=[_strip],
        validators=[DataRequired(message="Enter a title."), Length(max=150)],
    )
    due_date = DateField("Due date", validators=[Optional()])
    status = SelectField(
        "Status",
        choices=ACTIVITY_STATUSES,
        default="Pending",
        validators=[DataRequired(message="Choose a status.")],
    )
    # contact_id is genuinely optional (unlike Deal.contact_id, which
    # is required) -- 0 is a sentinel meaning "no contact", added as
    # the first choice by app/routes/activities.py alongside the
    # live-queried real contacts, and converted back to None before
    # saving. Choices are populated fresh on every GET and POST, same
    # safety reasoning as Deals' contact dropdown: a stale or deleted
    # contact id simply will not be in the current list and is
    # rejected by WTForms automatically.
    contact_id = SelectField("Contact", coerce=int, validators=[Optional()])
