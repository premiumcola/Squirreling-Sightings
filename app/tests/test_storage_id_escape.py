"""EventStore lookups refuse ids that are not one plain path segment.

Flask hands a ``..`` path segment through as ``<cam_id>``. The store
joined it onto ``motion_detection/`` and landed in the storage root, so
``POST /api/camera/../events/settings/confirm`` read ``settings.json``
as an event and wrote it back with ``confirmed: true`` added — a
wholesale rewrite of the one file the project only ever merges into.
``delete_event`` would have unlinked it. A ``*`` event id turned the
fallback walk into "any event", and the sprite sweep into "every sprite".
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from flask import Flask

from app import app_state
from app.routes import events as events_routes
from app.storage import EventStore

SECRET = {"telegram": {"token": "<BOT_TOKEN>"}}
EID = "20260830-101500-123456"


@pytest.fixture
def store(tmp_path: Path) -> EventStore:
    (tmp_path / "settings.json").write_text(json.dumps(SECRET))
    st = EventStore(str(tmp_path))
    st.add_event("cam1", {"event_id": EID, "time": "2026-08-30T10:15:00"})
    sprite = st.camera_dir("cam1") / "2026-08-30" / "scrub"
    sprite.mkdir()
    (sprite / f"{EID}.jpg").write_bytes(b"\xff\xd8")
    return st


@pytest.mark.parametrize("cam_id", ["..", ".", "", "cam1/..", "../motion_detection/cam1"])
def test_camera_id_cannot_leave_motion_detection(store, tmp_path, cam_id):
    assert store.get_event(cam_id, "settings") is None
    assert store.update_event(cam_id, "settings", {"pwned": True}) is False
    assert store.delete_event(cam_id, "settings")["json_deleted"] is False
    assert store.delete_event_by_id(cam_id, "settings") is False
    assert json.loads((tmp_path / "settings.json").read_text()) == SECRET


@pytest.mark.parametrize("event_id", ["*", "2026*", "?", "[0-9]*", "../settings", ".."])
def test_event_id_is_taken_literally(store, tmp_path, event_id):
    assert store.get_event("cam1", event_id) is None
    assert store.find_event_anywhere(event_id) is None
    assert store.update_event("cam1", event_id, {"pwned": True}) is False
    assert store.delete_event("cam1", event_id)["json_deleted"] is False
    assert store.delete_event_by_id("cam1", event_id) is False
    assert store.get_event("cam1", EID)["event_id"] == EID
    assert (store.camera_dir("cam1") / "2026-08-30" / "scrub" / f"{EID}.jpg").exists()
    assert json.loads((tmp_path / "settings.json").read_text()) == SECRET


def test_real_ids_still_resolve(store):
    assert store.get_event("cam1", EID)["event_id"] == EID
    assert store.delete_event("cam1", EID)["json_deleted"] is True
    assert not (store.camera_dir("cam1") / "2026-08-30" / "scrub" / f"{EID}.jpg").exists()


def test_confirm_route_cannot_rewrite_settings(store, tmp_path, monkeypatch):
    monkeypatch.setattr(app_state, "store", store, raising=False)
    monkeypatch.setattr(app_state, "storage_root", tmp_path, raising=False)
    app = Flask(__name__)
    app.register_blueprint(events_routes.bp)
    resp = app.test_client().post("/api/camera/../events/settings/confirm")
    assert resp.status_code == 404
    assert json.loads((tmp_path / "settings.json").read_text()) == SECRET
