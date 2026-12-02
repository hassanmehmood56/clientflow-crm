"""
Minimal placeholder landing page.

This exists only so that a successful login has somewhere real to go
before the actual Dashboard module (Phase 4) is built. It is
intentionally a single, bare page -- the real Dashboard UI is separate,
future work.
"""

from flask import Blueprint, render_template
from flask_login import login_required

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
@login_required
def index():
    return render_template("main/index.html")
