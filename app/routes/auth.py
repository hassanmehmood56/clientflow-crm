"""
Authentication blueprint: login and logout.

Security choices made here (see PROJECT_TRACKER.md for the full design
review):
- The exact same generic error message is used whether the email does
  not exist or the password is wrong, so a failed login never reveals
  which account exists (requirement #13).
- A dummy password hash is checked even when no user is found, so both
  failure cases take a similar amount of time -- otherwise an "unknown
  email" response would return noticeably faster than a "wrong
  password" response, which is itself a way to guess which emails have
  accounts.
- The `next` redirect target is validated before use, to prevent an
  open redirect (sending a user somewhere outside our own site right
  after they log in).
- Logout only accepts POST (never GET), so it is covered by the app's
  CSRF protection -- a plain link or an attacker's <img> tag can no
  longer log a user out as a side effect of loading a page.
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from app.forms import LoginForm
from app.models import User
from app.utils import is_safe_redirect_url, normalize_email

auth_bp = Blueprint("auth", __name__)

# Computed once, used only to keep the "unknown email" code path taking
# about as long as the "wrong password" path. This is never a real
# account's hash and is never stored anywhere.
_DUMMY_PASSWORD_HASH = generate_password_hash("not-a-real-password")

_LOGIN_ERROR_MESSAGE = "Invalid email or password."


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        email = normalize_email(form.email.data)
        user = User.query.filter_by(email=email).first()

        # Always run a hash comparison, even when no user was found,
        # so both outcomes take a similar amount of time.
        password_ok = check_password_hash(
            user.password_hash if user else _DUMMY_PASSWORD_HASH,
            form.password.data,
        )

        if user and password_ok:
            login_user(user)
            next_url = request.args.get("next")
            if next_url and is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(url_for("main.index"))

        flash(_LOGIN_ERROR_MESSAGE, "danger")

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
