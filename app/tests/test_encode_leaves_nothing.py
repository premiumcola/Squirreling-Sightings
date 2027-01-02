"""A failed encode must not leave a file behind.

ffmpeg creates its output before it encodes the first frame, so writing
straight to the final name turned every failed start into a 0-byte mp4
and every timeout into a 48-byte one. 560 of them had piled up under
``weather/``. Every encoder now writes ``<name>.mp4.part`` and publishes
it only after the result has been checked.

ffmpeg itself is not available here or in CI, so ``subprocess.run`` is
replaced by stand-ins that leave exactly what the real 5.1.9 leaves.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from app import media_encode, timelapse
from app.timelapse import TimelapseBuilder
from app.weather_service import _recaps
from app.weather_service._recaps import RecapsMixin

GOOD = b"\x00\x00\x00 ftypisom" + b"x" * 60_000


def _ffmpeg(written: bytes, rc: int = 0, raises: Exception | None = None):
    """Stand-in for ``subprocess.run``: creates the output, then ends."""

    def run(cmd, **_kw):
        Path(cmd[-1]).write_bytes(written)
        if raises:
            raise raises
        return SimpleNamespace(returncode=rc, stderr=b"boom", stdout=b"")

    return run


FAILURES = [
    pytest.param(_ffmpeg(b"", rc=1), id="failed-start"),
    pytest.param(_ffmpeg(b"x" * 48, raises=subprocess.TimeoutExpired("ffmpeg", 30)), id="timeout"),
    pytest.param(_ffmpeg(b"x" * 48), id="rc0-but-empty"),
    pytest.param(_ffmpeg(b"", raises=OSError("pipe")), id="pipe-error"),
]


def _names(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


@pytest.fixture(autouse=True)
def _ffmpeg_installed(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/ffmpeg")


# ── shared JPEG encoder: weather clips and the motion pre-roll ──────────


@pytest.mark.parametrize("run", FAILURES)
def test_a_failed_clip_encode_leaves_the_folder_empty(tmp_path, monkeypatch, run):
    monkeypatch.setattr(media_encode.subprocess, "run", run)
    out = tmp_path / "2026-08-28_120000.mp4"
    assert media_encode.encode_jpeg_frames_to_mp4([(0.0, b"jpg")], out, 15) is False
    assert _names(tmp_path) == []


def test_a_good_clip_gets_its_final_name(tmp_path, monkeypatch):
    monkeypatch.setattr(media_encode.subprocess, "run", _ffmpeg(GOOD))
    out = tmp_path / "clip.mp4"
    assert media_encode.encode_jpeg_frames_to_mp4([(0.0, b"jpg")], out, 15) is True
    assert _names(tmp_path) == ["clip.mp4"]
    assert out.read_bytes() == GOOD


def test_no_mp4_glob_can_see_an_unfinished_file(tmp_path):
    media_encode.part_path(tmp_path / "clip.mp4").write_bytes(b"x")
    assert list(tmp_path.rglob("*.mp4")) == []


def test_ffmpeg_is_told_the_container_explicitly():
    """It cannot infer mp4 from a ``.part`` name."""
    cmd = media_encode.build_jpeg_frames_cmd(Path("/s/a.mp4.part"), 15)
    assert cmd[-3:] == ["-f", "mp4", "/s/a.mp4.part"]


# ── timelapse builder ───────────────────────────────────────────────────


@pytest.fixture
def frames(tmp_path):
    folder = tmp_path / "frames"
    folder.mkdir()
    paths = []
    for i in range(3):
        path = folder / f"{i}.jpg"
        cv2.imwrite(str(path), np.full((48, 64, 3), 40 * i + 40, np.uint8))
        paths.append(path)
    return paths


@pytest.fixture
def films(tmp_path):
    folder = tmp_path / "films"
    folder.mkdir()
    return folder


@pytest.mark.parametrize("run", FAILURES)
def test_a_failed_timelapse_keeps_the_earlier_film(tmp_path, films, frames, monkeypatch, run):
    monkeypatch.setattr(timelapse.subprocess, "run", run)
    out = films / "2026-08-28.mp4"
    out.write_bytes(GOOD)
    assert TimelapseBuilder(tmp_path)._write_video_ffmpeg(frames, out, 10, (64, 48)) is None
    assert _names(films) == ["2026-08-28.mp4"]
    assert out.read_bytes() == GOOD


def test_a_good_timelapse_gets_its_final_name(tmp_path, films, frames, monkeypatch):
    monkeypatch.setattr(timelapse.subprocess, "run", _ffmpeg(GOOD))
    out = films / "day.mp4"
    result = TimelapseBuilder(tmp_path)._write_video_ffmpeg(frames, out, 10, (64, 48))
    assert result == str(out)
    assert _names(films) == ["day.mp4"]


class _Writer:
    """``cv2.VideoWriter`` that opens or not and writes a stub."""

    def __init__(self, opens: bool, written: bytes | None):
        self.opens, self.written = opens, written

    def __call__(self, path, *_a):
        if self.written is not None:
            Path(path).write_bytes(self.written)
        return self

    def isOpened(self):
        return self.opens

    def write(self, _img):
        pass

    def release(self):
        pass


def test_the_opencv_fallback_removes_its_own_stub(tmp_path, films, frames, monkeypatch):
    monkeypatch.setattr(timelapse.cv2, "VideoWriter", _Writer(True, b"x" * 48))
    out = films / "day.mp4"
    assert TimelapseBuilder(tmp_path)._write_video_opencv(frames, out, 10, (64, 48)) is None
    assert _names(films) == []


def test_an_earlier_film_is_not_reported_as_a_new_build(tmp_path, films, frames, monkeypatch):
    """ffmpeg failed and OpenCV never opened: the film that is still there
    is yesterday's, and the caller must hear that nothing was built."""
    monkeypatch.setattr(timelapse.cv2, "VideoWriter", _Writer(False, None))
    out = films / "day.mp4"
    out.write_bytes(GOOD)
    assert TimelapseBuilder(tmp_path)._write_video_opencv(frames, out, 10, (64, 48)) is None
    assert out.read_bytes() == GOOD


# ── weather recap ───────────────────────────────────────────────────────


@pytest.fixture
def clips(tmp_path):
    folder = tmp_path / "clips"
    folder.mkdir()
    paths = [folder / "a.mp4", folder / "b.mp4"]
    for path in paths:
        path.write_bytes(GOOD)
    return paths


@pytest.mark.parametrize("run", FAILURES)
def test_a_failed_recap_leaves_neither_film_nor_list(films, clips, monkeypatch, run):
    monkeypatch.setattr(_recaps.subprocess, "run", run)
    assert RecapsMixin._concat_clips(clips, films / "2026-08.mp4") == 0
    assert _names(films) == []


def test_a_good_recap_gets_its_final_name(films, clips, monkeypatch):
    class _Capture:
        def __init__(self, _path):
            pass

        def get(self, prop):
            return 150 if prop == cv2.CAP_PROP_FRAME_COUNT else 15.0

        def release(self):
            pass

    monkeypatch.setattr(_recaps.subprocess, "run", _ffmpeg(GOOD))
    monkeypatch.setattr(cv2, "VideoCapture", _Capture)
    assert RecapsMixin._concat_clips(clips, films / "2026-08.mp4") == 10
    assert _names(films) == ["2026-08.mp4"]
