"""The retention sweep retires an event as a whole or not at all.

It used to judge every file by its own mtime. A manifest rewritten after
the recording (label, clip rescue) was newer than its clip, so only the
clip went to the trash — and ``purge_orphans`` deleted the manifest for
good on the next start. Of 517 trashed clips in the 2026-11 archive 319
had lost their manifest, and with it species and label.
"""

from __future__ import annotations

import json
import os
import time

import pytest

from app import app_state
from app.storage import EventStore
from app.trash import restore

CAM, DAY, EID = "cam_a", "2026-08-01", "20260801-080000-000001"
REL = f"motion_detection/{CAM}/{DAY}"


@pytest.fixture
def put(tmp_path):
    def _put(name: str, content: bytes, days_old: int):
        path = tmp_path / REL / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        stamp = time.time() - days_old * 86400
        os.utime(path, (stamp, stamp))
        return path

    return _put


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = EventStore(str(tmp_path))
    monkeypatch.setattr(app_state, "store", s, raising=False)
    return s


def _manifest() -> bytes:
    return json.dumps(
        {
            "event_id": EID,
            "camera_id": CAM,
            "labels": ["cat"],
            "video_relpath": f"{REL}/{EID}.mp4",
            "snapshot_relpath": f"{REL}/{EID}.jpg",
        }
    ).encode()


def _left(tmp_path) -> set:
    return {p.name for p in (tmp_path / "motion_detection").rglob("*") if p.is_file()}


def test_a_rewritten_manifest_goes_with_its_clip_and_comes_back(tmp_path, put, store):
    put(f"{EID}.mp4", b"clip", 90)
    put(f"{EID}.jpg", b"snapshot", 90)
    manifest = put(f"{EID}.json", _manifest(), 2)

    store.cleanup_old(30)
    store.purge_orphans()
    assert _left(tmp_path) == set()

    assert restore(CAM, EID)
    assert json.loads(manifest.read_text(encoding="utf-8"))["labels"] == ["cat"]
    assert _left(tmp_path) == {f"{EID}.{ext}" for ext in ("mp4", "jpg", "json")}


def test_a_clip_inside_the_window_keeps_its_older_snapshot(tmp_path, put, store):
    put(f"{EID}.mp4", b"clip", 20)
    put(f"{EID}.jpg", b"snapshot", 40)
    put(f"{EID}.json", _manifest(), 40)

    assert store.cleanup_old(30) == 0
    assert len(_left(tmp_path)) == 3


def test_the_contact_sheet_never_replaces_the_snapshot(tmp_path, put, store):
    put(f"{EID}.mp4", b"clip", 90)
    snapshot = put(f"{EID}.jpg", b"snapshot", 90)
    put(f"{EID}.json", _manifest(), 90)
    # Rebuilt by the boot sweep, so it is newer than what it shows.
    put(f"scrub/{EID}.jpg", b"contact sheet", 1)

    store.cleanup_old(30)
    assert _left(tmp_path) == set(), "a fresh contact sheet does not keep an old event alive"

    assert restore(CAM, EID)
    assert snapshot.read_bytes() == b"snapshot"


def test_an_old_contact_sheet_does_not_overwrite_it_either(tmp_path, put, store):
    put(f"{EID}.mp4", b"clip", 90)
    snapshot = put(f"{EID}.jpg", b"snapshot", 90)
    put(f"{EID}.json", _manifest(), 90)
    put(f"scrub/{EID}.jpg", b"contact sheet", 90)

    store.cleanup_old(30)
    assert restore(CAM, EID)
    assert snapshot.read_bytes() == b"snapshot"
