"""
Small shared helpers used by more than one part of the app.

Kept deliberately tiny -- this is not a general "utilities" dump, just
the couple of one-line functions that both the login route and the
`flask create-admin` CLI command need to behave identically.
"""

from datetime import datetime, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from flask import current_app


def _utc_now():
    """Current instant in UTC. Separate function so tests can pin it."""
    return datetime.now(timezone.utc)


def local_today():
    """Today's date in the application's time zone (APP_TIMEZONE,
    default Asia/Karachi).

    Used for every due-date comparison (overdue / upcoming), so the
    answer is the user's local calendar date no matter what time zone
    the server or container runs in -- e.g. at 21:00 UTC it is already
    tomorrow in Pakistan. Only this "what day is it" decision is
    localised; due_date is a plain DATE and stored timestamps remain
    UTC, so no stored value is converted.
    """
    tz = ZoneInfo(current_app.config["APP_TIMEZONE"])
    return _utc_now().astimezone(tz).date()


def normalize_email(email):
    """Trim whitespace and lowercase an email address.

    Used everywhere an email is read from user input (login form, the
    admin seed command) so the same address always matches the same
    database row, regardless of how it was typed.
    """
    return email.strip().lower() if email else email


def is_safe_redirect_url(target):
    """True if `target` is a path on our own site, not an external URL.

    Flask-Login's `next` parameter says where to send the user after a
    successful login. If we redirected to it without checking, a
    malicious link could set `next` to an external site (an open
    redirect) and use our own login page to send people somewhere else
    right after they've just typed their password. A safe target has no
    scheme (e.g. "https://") and no network location (e.g.
    "evil.example.com") -- it is a plain relative path like "/contacts".
    """
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc
