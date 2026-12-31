"""EventStore id lookups probe the two write locations before walking.

``get_event`` / ``update_event`` run several times per recorded clip, and
each used to ``rglob`` the camera's entire tree — every clip, thumb,
tracks sidecar and scrub sprite ever kept. ``add_event`` only ever writes
to the camera root or the id's date folder, so those are stat-probed
first; the walk is left for events that sit anywhere else.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.storage import EventStore

CAM = "cam1"
EID = "20260830-101500-123456"


@pytest.fixture
def store(tmp_path: Path) -> EventStore:
    return EventStore(str(tmp_path))


def _no_walk(monkeypatch):
    def boom(self, pattern):
        raise AssertionError(f"walked the tree for {pattern!r}")

    monkeypatch.setattr(Path, "rglob", boom)


def test_standard_layout_is_found_without_a_walk(store, monkeypatch):
    store.add_event(CAM, {"event_id": EID, "time": "2026-08-30T10:15:00"})
    _no_walk(monkeypatch)
    assert store.get_event(CAM, EID)["event_id"] == EID
    assert store.update_event(CAM, EID, {"event_id": EID, "confirmed": True})
    assert store.get_event(CAM, EID)["confirmed"] is True
    assert store.find_event_anywhere(EID)["camera_id"] == CAM


def test_legacy_root_layout_is_found_without_a_walk(store, monkeypatch):
    store.add_event(CAM, {"event_id": "tl_2026-08-30_daily"})
    _no_walk(monkeypatch)
    assert store.get_event(CAM, "tl_2026-08-30_daily")["event_id"] == "tl_2026-08-30_daily"


def test_an_event_outside_both_locations_is_still_found(store):
    # e.g. carried over by a camera merge into another day's folder
    odd = store.camera_dir(CAM) / "2026-08-29"
    odd.mkdir(parents=True)
    (odd / f"{EID}.json").write_text(json.dumps({"event_id": EID}))
    assert store.get_event(CAM, EID) == {"event_id": EID}
    assert store.update_event(CAM, EID, {"event_id": EID, "x": 1})
    assert json.loads((odd / f"{EID}.json").read_text()) == {"event_id": EID, "x": 1}


def test_a_root_copy_wins_like_the_walk_did(store):
    store.add_event(CAM, {"event_id": EID, "where": "day"})
    (store.camera_dir(CAM) / f"{EID}.json").write_text(json.dumps({"where": "root"}))
    assert store.get_event(CAM, EID) == {"where": "root"}


def test_a_missing_event_is_none(store):
    store.add_event(CAM, {"event_id": EID})
    assert store.get_event(CAM, "20260830-101500-999999") is None
    assert store.update_event(CAM, "20260830-101500-999999", {}) is False
