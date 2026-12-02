"""
Custom Flask CLI commands.

`flask create-admin` is the seed strategy for the single account this
app needs (per the locked project scope, there are no roles or
multiple accounts -- this just creates the one login). The password is
always typed interactively and is never written to a file, an
environment variable, or the command line itself, so it can never end
up in shell history or get accidentally committed.
"""

import click
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import User
from app.utils import normalize_email


@click.command("create-admin")
@click.option("--email", prompt="Admin email")
@with_appcontext
def create_admin(email):
    """Create the application's login account.

    If an account with this email already exists, nothing is changed
    -- the database's own unique constraint on email is the final
    safety net, but this check gives a clear message instead of a raw
    database error.
    """
    email = normalize_email(email)

    existing = User.query.filter_by(email=email).first()
    if existing is not None:
        click.echo(f"A user with email '{email}' already exists. No changes made.")
        return

    password = click.prompt(
        "Admin password", hide_input=True, confirmation_prompt=True
    )
    if not password:
        click.echo("Password cannot be empty. No user was created.")
        return

    user = User(email=email, password_hash=generate_password_hash(password))
    db.session.add(user)
    db.session.commit()
    click.echo(f"Created user '{email}'.")
