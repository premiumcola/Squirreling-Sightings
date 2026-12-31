"""The OpenCV fallback's H.264 pipe must not outlive its own failure.

`_write_clip_ffmpeg` returns False on a timeout or a broken pipe, and the
caller then writes an mp4v clip to the SAME path. `communicate(timeout=)`
does not kill the child on timeout (Python's subprocess docs say so), so
before this was pinned a slow libx264 kept writing that file underneath
the mp4v writer and left whichever bytes landed last.
"""

from __future__ import annotations

import subprocess

import numpy as np

from app.camera_runtime._recording._opencv_fallback import OpenCVFallbackMixin


class _SlowEncoder:
    """Accepts every frame, then never finishes — like libx264 on a
    long 1440p clip on a busy box."""

    def __init__(self):
        self.stdin = _Sink()
        self.returncode = None
        self.killed = False
        self.waited = False

    def communicate(self, timeout=None):
        raise subprocess.TimeoutExpired("ffmpeg", timeout)

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        self.waited = True
        self.returncode = -9
        return self.returncode


class _Sink:
    closed = False

    def write(self, data):
        return len(data)

    def close(self):
        self.closed = True


class _Rt(OpenCVFallbackMixin):
    camera_id = "cam1"

    def _is_frame_valid(self, frame):
        return True

    def _is_frame_too_different(self, frame, ref):
        return False


def _frames(n=3):
    return [np.zeros((8, 8, 3), dtype=np.uint8) for _ in range(n)]


def test_a_timed_out_encoder_is_killed_before_the_fallback_runs(tmp_path, monkeypatch):
    proc = _SlowEncoder()
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: proc)

    ok = _Rt()._write_clip_ffmpeg(_frames(), 10.0, tmp_path / "clip.mp4")

    assert ok is False
    assert proc.killed, "the encoder kept running while mp4v wrote the same file"
    assert proc.waited, "the killed encoder was never reaped"


def test_a_finished_encoder_is_left_alone(tmp_path, monkeypatch):
    proc = _SlowEncoder()
    proc.returncode = 0
    proc.communicate = lambda timeout=None: (b"", b"")
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: proc)

    ok = _Rt()._write_clip_ffmpeg(_frames(), 10.0, tmp_path / "clip.mp4")

    assert ok is True
    assert not proc.killed
