"""The daily sweep for videos that cannot contain a picture.

It deletes for good and nobody watches it, so most of this file is about
what it must leave alone.
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import pytest

from app import app_state, maintenance
from app.broken_media import MIN_AGE_S, sweep_broken_videos
from app.media_index import MIN_VIDEO_BYTES

OLD = MIN_AGE_S + 60
PLAYABLE = b"\x00\x00\x00 ftypisom" + b"x" * MIN_VIDEO_BYTES


def _put(root: Path, rel: str, content: bytes = b"", age_s: float = OLD) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    stamp = time.time() - age_s
    os.utime(path, (stamp, stamp))
    return path


@pytest.mark.parametrize(
    "rel",
    [
        "weather/cam1/fog/2026-08-28_120000.mp4",
        "weather/recaps/2026-08.mp4",
        "timelapse/cam1/2026-08-28.mp4",
        "motion_detection/cam1/2026-09-04/20260904-102030-078948.preroll.mp4",
        "adhoc_clips/cam1/clip.mp4",
    ],
)
@pytest.mark.parametrize("content", [b"", b"x" * 48], ids=["empty", "48-bytes"])
def test_a_stub_without_an_entry_goes(tmp_path, rel, content):
    stub = _put(tmp_path, rel, content)
    assert sweep_broken_videos(tmp_path) == 1
    assert not stub.exists()


def test_an_abandoned_part_file_goes_whatever_its_size(tmp_path):
    part = _put(tmp_path, "weather/cam1/snow/a.mp4.part", PLAYABLE)
    _put(tmp_path, "weather/cam1/snow/a.json", b"{}")
    assert sweep_broken_videos(tmp_path) == 1
    assert not part.exists()


@pytest.mark.parametrize(
    ("rel", "content", "age_s"),
    [
        pytest.param("weather/cam1/fog/a.mp4", PLAYABLE, OLD, id="playable"),
        pytest.param("weather/cam1/fog/a.mp4", b"", 60, id="still-being-written"),
        pytest.param("weather/cam1/fog/a.mp4.part", b"x", 60, id="running-encode"),
        pytest.param("motion_detection/cam1/d/a.raw.mp4", b"", OLD, id="raw-clip"),
        pytest.param("motion_detection/cam1/d/a.jpg", b"", OLD, id="picture"),
        pytest.param("weather/cam1/fog/a.mp4", b"z" * 5000, OLD, id="damaged-but-large"),
        pytest.param(".trash/cam1/a/a.mp4", b"", OLD, id="trash"),
    ],
)
def test_everything_else_stays(tmp_path, rel, content, age_s):
    path = _put(tmp_path, rel, content, age_s)
    assert sweep_broken_videos(tmp_path) == 0
    assert path.exists()


@pytest.mark.parametrize(
    ("video", "entry"),
    [
        ("weather/cam1/fog/a.mp4", "weather/cam1/fog/a.json"),
        ("motion_detection/cam1/d/a.mp4", "motion_detection/cam1/d/a.json"),
        ("timelapse/cam1/day.mp4", "motion_detection/cam1/d/tl_day.json"),
    ],
)
def test_a_video_with_an_entry_stays_and_is_named_in_the_log(tmp_path, caplog, video, entry):
    path = _put(tmp_path, video)
    _put(tmp_path, entry, b"{}")
    with caplog.at_level(logging.INFO):
        assert sweep_broken_videos(tmp_path) == 0
    assert path.exists()
    assert "1 leere Videos mit Eintrag behalten" in caplog.text


def test_the_log_counts_per_camera(tmp_path, caplog):
    for cam, n in (("cam1", 2), ("cam2", 1)):
        for i in range(n):
            _put(tmp_path, f"weather/{cam}/fog/{i}.mp4")
    with caplog.at_level(logging.INFO):
        assert sweep_broken_videos(tmp_path) == 3
    assert "3 unbrauchbare Videos entfernt (cam1: 2, cam2: 1)" in caplog.text


def test_one_locked_file_does_not_stop_the_rest(tmp_path, monkeypatch):
    locked = _put(tmp_path, "weather/cam1/fog/a.mp4")
    other = _put(tmp_path, "weather/cam1/fog/b.mp4")
    real = Path.unlink

    def unlink(self, *a, **k):
        if self == locked:
            raise PermissionError("locked")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "unlink", unlink)
    assert sweep_broken_videos(tmp_path) == 1
    assert not other.exists()


@pytest.mark.parametrize(("enabled", "left"), [(True, False), (False, True)])
def test_it_runs_daily_and_obeys_the_cleanup_switch(tmp_path, monkeypatch, enabled, left):
    stub = _put(tmp_path, "weather/cam1/fog/a.mp4")
    monkeypatch.setattr(app_state, "storage_root", tmp_path, raising=False)
    monkeypatch.setattr(maintenance, "auto_cleanup_enabled", lambda: enabled)
    monkeypatch.setattr(maintenance.threading.Timer, "start", lambda self: None)
    for name in ("_sweep_motion_clips", "_sweep_camera_timelapses", "_sweep_trash"):
        monkeypatch.setattr(maintenance, name, lambda _log: None)
    for name in ("_sweep_bird_species", "_sweep_bird_dossier_prebuild"):
        monkeypatch.setattr(maintenance, name, lambda _log: None)
    monkeypatch.setattr(maintenance, "_sweep_tracking_backfill", lambda _log, first_run: None)
    maintenance._run_daily_cleanup()
    assert stub.exists() is left
