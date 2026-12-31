"""The Mediathek-Verwaltung panel's data — one source, server-side.

The two maintenance panels hydrated from two different places and one of
them did not work: ``weather/maintenance.js`` painted its sliders from
``/api/bootstrap``'s ``data.app.weather``, but ``bootstrap_state()``
returns five keys and ``app`` is not one of them, so every weather slider
showed the Jinja literal forever — a saved 30 came back as the shipped
90 on the next reload. The Mediathek slider hydrated from
``state.config.storage`` inside the cam-edit hydrate path, a third route
through a fourth object.

Now the panel is rendered with its values already in it. The context
processor below injects :func:`~retention_catalog.panel_groups` into
every template render, so the markup Flask sends already carries the
resolved numbers and toggle states — no fetch, no paint-then-repaint,
and nothing to forget when a category is added.

No ``GET`` endpoint for the panel values: nothing would call it. The
panel is complete when Flask sends the page, and the save path
(``POST /api/settings/app``) already echoes success.

The one ``GET`` here is the sweep's dry run,
``/api/media/cleanup/preview``: before a restored backup of half a year
is thinned out, the operator reads what a given window would retire —
per camera, per species, in bytes — without a file moving.

Its own module rather than a few more lines in ``routes/bootstrap/``
(which had itself outgrown the 500-line ceiling and is now a package) or
``routes/weather.py`` (746, and an extraction in flight).
"""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from .. import app_state
from ..retention_catalog import panel_groups
from ..retention_preview import preview_cleanup

bp = Blueprint("retention_panel", __name__)


@bp.app_context_processor
def inject_retention_groups() -> dict:
    """``retention_groups`` for ``partials/_maintenance_panel.html``.

    Registered app-wide from this blueprint so the partial does not
    depend on which view rendered it. The template guards with
    ``retention_groups or []`` anyway, so a render in a context where
    this blueprint is not registered degrades to "no retention block"
    instead of raising.
    """
    return {"retention_groups": panel_groups()}


@bp.get("/api/media/cleanup/preview")
def api_media_cleanup_preview():
    """Dry run of the retention sweep. Query: ``retention_days`` (default:
    the configured window), optional ``keep``, ``every_days`` and
    ``unnamed_bird_days`` to try a rule before saving it. Moves nothing."""
    from ..maintenance import resolve_retention_days

    try:
        days = request.args.get("retention_days", type=int)
        if days is None:
            days = resolve_retention_days()
        summary = preview_cleanup(
            app_state.store,
            days,
            keep=request.args.get("keep", type=int),
            every_days=request.args.get("every_days", type=int),
            unnamed_bird_days=request.args.get("unnamed_bird_days", type=int),
        )
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True, **summary})
