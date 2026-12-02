"""
WTForms form definitions.

Using Flask-WTF gives us two things for free on every form: automatic
CSRF protection (a hidden token that proves the submission really came
from our own page) and server-side validation with friendly per-field
error messages.
"""

from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField
from wtforms.validators import DataRequired, Email, Length


class LoginForm(FlaskForm):
    email = StringField(
        "Email",
        validators=[DataRequired(message="Enter your email."), Email(message="Enter a valid email address.")],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(message="Enter your password."), Length(min=1, max=128)],
    )
