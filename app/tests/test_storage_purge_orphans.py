"""purge_orphans: which sidecars go, which stay — and no walk per sidecar.

The sidecar passes used to rglob the camera tree once per tracks.json and
once per best.jpg to ask "does my event still exist?". The answer now
comes from the manifests the first pass kept, so these tests pin the
answer itself: same verdicts, one walk per pass.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.storage import EventStore

CAM = "cam1"
DAY = "2026-08-30"


@pytest.fixture
def store(tmp_path: Path) -> EventStore:
    return EventStore(str(tmp_path))


def _day(store: EventStore) -> Path:
    d = store.camera_dir(CAM) / DAY
    d.mkdir(parents=True, exist_ok=True)
    return d


def _event(store: EventStore, eid: str, *, with_mp4: bool) -> None:
    d = _day(store)
    rel = f"motion_detection/{CAM}/{DAY}/{eid}.mp4"
    (d / f"{eid}.json").write_text(json.dumps({"event_id": eid, "video_relpath": rel}))
    if with_mp4:
        (d / f"{eid}.mp4").write_bytes(b"v")
    (d / f"{eid}.tracks.json").write_text("{}")
    (d / f"{eid}.best.jpg").write_bytes(b"j")


def test_sidecars_follow_their_manifest(store):
    _event(store, "20260830-100000-000001", with_mp4=True)  # healthy
    _event(store, "20260830-100000-000002", with_mp4=False)  # orphan manifest
    d = _day(store)
    (d / "20260830-100000-000003.tracks.json").write_text("{}")  # no manifest
    (d / "20260830-100000-000003.best.jpg").write_bytes(b"j")
    # A manifest in the camera root still vouches for a sidecar in a day folder.
    (store.camera_dir(CAM) / "legacy1.json").write_text(json.dumps({"event_id": "legacy1"}))
    (d / "legacy1.tracks.json").write_text("{}")

    removed = store.purge_orphans()

    left = sorted(p.name for p in d.iterdir())
    assert left == [
        "20260830-100000-000001.best.jpg",
        "20260830-100000-000001.json",
        "20260830-100000-000001.mp4",
        "20260830-100000-000001.tracks.json",
        "legacy1.tracks.json",
    ]
    # manifest + tracks + best of 000002, tracks + best of 000003
    assert removed == 5


def test_one_walk_per_pass_not_per_sidecar(store, monkeypatch):
    for i in range(20):
        _event(store, f"20260830-1000{i:02d}-000000", with_mp4=i % 2 == 0)
    patterns: list[str] = []
    real = Path.rglob

    def counting(self, pattern):
        patterns.append(pattern)
        return real(self, pattern)

    monkeypatch.setattr(Path, "rglob", counting)
    assert store.purge_orphans() == 30
    assert sorted(patterns) == ["*.best.jpg", "*.json", "*.tracks.json"]


def test_event_recorded_mid_purge_keeps_its_sidecars(store, monkeypatch):
    # The manifest lands after the first pass listed the JSONs but before
    # the sidecar pass runs — a clip finishing while a rescan is underway.
    d = _day(store)
    eid = "20260830-120000-000000"
    (d / f"{eid}.mp4").write_bytes(b"v")
    (d / f"{eid}.tracks.json").write_text("{}")
    (d / f"{eid}.best.jpg").write_bytes(b"j")
    real = Path.rglob

    def late_manifest(self, pattern):
        if pattern == "*.tracks.json":
            rel = f"motion_detection/{CAM}/{DAY}/{eid}.mp4"
            (d / f"{eid}.json").write_text(json.dumps({"event_id": eid, "video_relpath": rel}))
        return real(self, pattern)

    monkeypatch.setattr(Path, "rglob", late_manifest)
    assert store.purge_orphans() == 0
    assert (d / f"{eid}.tracks.json").exists()
    assert (d / f"{eid}.best.jpg").exists()
