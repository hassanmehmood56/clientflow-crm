"""
WTForms form definitions.

Using Flask-WTF gives us two things for free on every form: automatic
CSRF protection (a hidden token that proves the submission really came
from our own page) and server-side validation with friendly per-field
error messages.
"""

from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, Optional

from app.models import LEAD_PRIORITIES, LEAD_STATUSES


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
