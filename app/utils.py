"""
Small shared helpers used by more than one part of the app.

Kept deliberately tiny -- this is not a general "utilities" dump, just
the couple of one-line functions that both the login route and the
`flask create-admin` CLI command need to behave identically.
"""

from urllib.parse import urlparse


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
