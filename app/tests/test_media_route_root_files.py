"""``/media/<path>`` serves media, not the storage root's own files.

The route hands the whole storage root to ``send_from_directory``. That
root also holds ``settings.json`` — Telegram token, chat ids, RTSP
passwords — plus its ``.bak`` rotations and the identity registries. A
plain ``GET /media/settings.json`` returned all of it unredacted, past
every masking ``routes/_secrets.py`` does for the JSON API.

Every URL the app builds under ``/media/`` points into a subfolder
(motion_detection/, timelapse/, weather/, .trash/, debug/, …), so a
root-level file is never a legitimate target.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from flask import Flask

from app import app_state
from app.routes.bootstrap import bp as bootstrap_bp


@pytest.fixture
def client(monkeypatch, tmp_storage_root: Path):
    (tmp_storage_root / "settings.json").write_text('{"telegram": {"token": "x"}}')
    (tmp_storage_root / "settings.json.bak").write_text('{"telegram": {"token": "x"}}')
    clip_dir = tmp_storage_root / "motion_detection" / "cam1" / "2026-08-30"
    clip_dir.mkdir(parents=True)
    (clip_dir / "e1.jpg").write_bytes(b"\xff\xd8jpeg")
    (tmp_storage_root / ".trash").mkdir()
    (tmp_storage_root / ".trash" / "e2.jpg").write_bytes(b"\xff\xd8jpeg")

    app = Flask(__name__)
    app.register_blueprint(bootstrap_bp)
    monkeypatch.setattr(app_state, "storage_root", tmp_storage_root, raising=False)
    return app.test_client()


@pytest.mark.parametrize(
    "url",
    [
        "/media/settings.json",
        "/media/settings.json.bak",
        "/media/./settings.json",
        "/media/motion_detection/../settings.json",
    ],
)
def test_root_level_files_are_not_served(client, url):
    resp = client.get(url)
    assert resp.status_code == 404
    assert b"token" not in resp.data


def test_media_in_subfolders_is_still_served(client):
    resp = client.get("/media/motion_detection/cam1/2026-08-30/e1.jpg")
    assert resp.status_code == 200
    assert resp.data == b"\xff\xd8jpeg"
    assert client.get("/media/.trash/e2.jpg").status_code == 200
