"""
Application time zone tests (Docker Phase 1A).

"Today" for due-date logic is the Asia/Karachi (UTC+05:00) calendar
date, independent of the server or container time zone. These tests
pin the current instant so the behaviour is checked deterministically
at the day boundary, where a UTC-based "today" would give a different
answer.
"""

from datetime import date, datetime, timezone

import pytest

from app import create_app
from app.extensions import db
from app.models import Activity
from app.utils import local_today
from config import DEFAULT_APP_TIMEZONE, ConfigurationError, TestConfig

# 20:30 UTC on 12 Dec 2026 is 01:30 on 13 Dec 2026 in Pakistan.
AFTER_PK_MIDNIGHT_UTC = datetime(2026, 12, 12, 20, 30, tzinfo=timezone.utc)
# 18:30 UTC on 12 Dec 2026 is 23:30 on 12 Dec 2026 in Pakistan.
BEFORE_PK_MIDNIGHT_UTC = datetime(2026, 12, 12, 18, 30, tzinfo=timezone.utc)


def _pin_now(monkeypatch, instant):
    monkeypatch.setattr("app.utils._utc_now", lambda: instant)


def _add_activity(app, **kwargs):
    kwargs.setdefault("type", "task")
    kwargs.setdefault("status", "Pending")
    with app.app_context():
        db.session.add(Activity(**kwargs))
        db.session.commit()


def test_default_app_timezone_is_karachi(app):
    assert DEFAULT_APP_TIMEZONE == "Asia/Karachi"
    assert app.config["APP_TIMEZONE"] == "Asia/Karachi"


def test_local_today_rolls_over_at_pakistan_midnight(app, monkeypatch):
    with app.app_context():
        _pin_now(monkeypatch, BEFORE_PK_MIDNIGHT_UTC)
        assert local_today() == date(2026, 12, 12)

        _pin_now(monkeypatch, AFTER_PK_MIDNIGHT_UTC)
        assert local_today() == date(2026, 12, 13)  # UTC is still the 12th


def test_activities_list_uses_pakistan_date_for_overdue(logged_in_client, app, monkeypatch):
    _pin_now(monkeypatch, AFTER_PK_MIDNIGHT_UTC)
    _add_activity(app, title="Due On The Twelfth", due_date=date(2026, 12, 12))
    _add_activity(app, title="Due On The Thirteenth", due_date=date(2026, 12, 13))

    html = logged_in_client.get("/activities/").get_data(as_text=True)

    # Pakistan date is the 13th: the 12th is overdue, the 13th is not.
    twelfth = html.split("Due On The Twelfth")[0].rsplit("<article", 1)[1]
    thirteenth = html.split("Due On The Thirteenth")[0].rsplit("<article", 1)[1]
    assert "cf-row-overdue" in twelfth
    assert "cf-row-overdue" not in thirteenth


def test_dashboard_uses_pakistan_date_for_overdue_split(logged_in_client, app, monkeypatch):
    _pin_now(monkeypatch, AFTER_PK_MIDNIGHT_UTC)
    _add_activity(app, title="Due On The Twelfth", due_date=date(2026, 12, 12))
    _add_activity(app, title="Due On The Thirteenth", due_date=date(2026, 12, 13))

    html = logged_in_client.get("/").get_data(as_text=True)
    _, rest = html.split("Overdue Activities", 1)
    overdue_section, upcoming_section = rest.split("Upcoming Activities", 1)

    assert "Due On The Twelfth" in overdue_section
    assert "Due On The Thirteenth" in upcoming_section
    assert "Due On The Thirteenth" not in overdue_section


def test_invalid_app_timezone_fails_at_startup():
    class Cfg(TestConfig):
        APP_TIMEZONE = "Mars/Olympus_Mons"

    with pytest.raises(ConfigurationError, match="APP_TIMEZONE"):
        create_app(Cfg)
