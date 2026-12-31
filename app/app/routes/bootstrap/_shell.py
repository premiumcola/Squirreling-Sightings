"""The app shell: index page, media files, service worker, shell version."""

from __future__ import annotations

import posixpath
from pathlib import Path

from flask import abort, jsonify, make_response, render_template, send_from_directory

from ... import app_state
from ._blueprint import bp


@bp.get('/')
def index():
    """The app shell.

    Explicitly no-store, and it matters more than it looks: this document
    is the ONLY carrier of the two ?v= cache-bust stamps and of the
    shell-version meta tag the staleness guard reads. Served with no
    Cache-Control, no ETag and no Last-Modified — as it was — the service
    worker could pin a browser to an old shell after a single transient
    network failure, and that old shell then hands out old ?v= values for
    everything else. One stale response propagating into a stale build is
    exactly the failure this whole chain has been fighting.
    """
    resp = make_response(render_template('index.html'))
    resp.headers['Cache-Control'] = 'no-store, must-revalidate'
    return resp


@bp.get('/media/<path:subpath>')
def media_file(subpath):
    """Media under the storage root's subfolders — never a root-level file.

    The root itself holds settings.json (Telegram token, chat ids, RTSP
    passwords), its .bak rotations and the identity registries; every URL
    the app builds under /media/ points into a subfolder. Normalised first,
    so ``./x`` and ``dir/../x`` cannot sneak a root file past the check.
    """
    if "/" not in posixpath.normpath(subpath).strip("/"):
        abort(404)
    return send_from_directory(app_state.storage_root, subpath)


@bp.get('/sw.js')
def service_worker():
    """Serve the service worker from the app root so its scope covers
    the entire site. max_age=0 stops the browser from caching the SW
    itself — otherwise updates land 24h late."""
    # parents[3] — this file sits at app/app/routes/bootstrap/_shell.py,
    # so four levels up is the `app/` root that holds `web/static`. It
    # was parents[2] while this lived in routes/bootstrap.py; the count
    # tracks the file's depth, not the target.
    web_static = Path(__file__).resolve().parents[3] / "web" / "static"
    return send_from_directory(
        str(web_static),
        "sw.js",
        mimetype="application/javascript",
        max_age=0,
    )


@bp.get('/version.json')
def app_version():
    """The shell version the service worker derives its cache name from.

    Hashes the compiled ``app.css`` AND every file under ``static/js``
    (see ``lifecycle.shell_hash``). The css-only version of this claimed
    to be "a faithful proxy for the entire front-end shell" and was not:
    a JavaScript-only deploy left the hash untouched, so the SW kept its
    old cache and the browser kept the old modules.
    """
    from ...lifecycle import shell_hash

    return jsonify({"shell_hash": shell_hash()})
