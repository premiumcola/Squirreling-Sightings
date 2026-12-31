"""The stream-copy recorder never outlives its clip.

Three ways it could: the light goes off, every frame is rejected before
the recording step and nothing ever closes the clip;
a camera restart ended the capture loop but nobody ended the ffmpeg it
had started; and a camera that goes silent leaves
ffmpeg waiting on the socket for ever — its own ``-t`` counts stream
time, and no stream time passes. The archive of 16.11.2026 held raw
files of up to 157 GB from a recorder that ran for days.

The processes here are real; ``sh -c 'read _'`` ends on the ``q`` line
exactly like ffmpeg does.
"""

from __future__ import annotations

import subprocess
import threading
import time
import types
from datetime import datetime, timedelta

import numpy as np
import pytest

import app.camera_runtime._recording._ffmpeg_clip as clip_mod
from app.camera_runtime._capture import CaptureMixin
from app.camera_runtime._main_loop import MainLoopMixin
from app.camera_runtime._recording._ffmpeg_clip import FfmpegClipMixin
from app.camera_runtime._recording_step import RecordingStepMixin

_POPEN = subprocess.Popen


@pytest.fixture
def recorder():
    procs = []

    def _spawn(*_a, **_kw):
        proc = _POPEN(["sh", "-c", "read _"], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        procs.append(proc)
        return proc

    yield _spawn
    for proc in procs:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)
        proc.stdin.close()


def _ends(proc, within_s: float = 4.0) -> bool:
    deadline = time.monotonic() + within_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return True
        time.sleep(0.02)
    return False


class _Cam(MainLoopMixin, RecordingStepMixin, FfmpegClipMixin):
    def __init__(self, root):
        self.camera_id = "acme_cam_garden_113"
        self.cfg = {"rtsp_url": "rtsp://cam.lan/main"}
        self.global_cfg = {"processing": {}, "storage": {"root": str(root)}}
        self.running = False
        self._recording = False
        self._ffmpeg_proc = None
        self._rec_corrupt_frames = 0
        self._rec_event_meta = None
        self._rec_start_time = None
        self._last_motion_ts = None
        self.finalized: list[str] = []

    def _set_clip_stage(self, *_a):
        return None

    def _write_recording_event_stub(self, *_a, **_kw):
        return None

    def _reencode_motion_clip(self, _raw, event_id, *_a, proc=None, **_kw):
        self._await_ffmpeg_exit(proc)
        self.finalized.append(event_id)


def _open_clip(cam, proc, root) -> None:
    now = datetime.now()
    cam._recording = True
    cam._ffmpeg_proc = proc
    cam._ffmpeg_out_path = root / "e1.raw.mp4"
    cam._ffmpeg_start_time = cam._rec_start_time = now - timedelta(seconds=9)
    cam._last_motion_ts = now - timedelta(seconds=1)
    cam._rec_event_id = "e1"
    cam._rec_event_meta = {"event_id": "e1", "labels": ["person"]}
    cam._rec_preroll_frames = []


def test_a_camera_restart_ends_the_running_recorder(recorder, tmp_path):
    cam, proc = _Cam(tmp_path), recorder()
    _open_clip(cam, proc, tmp_path)

    cam._loop()  # running is already False: this is the loop leaving

    assert _ends(proc), "the recorder outlived the camera that started it"
    deadline = time.monotonic() + 2
    while not cam.finalized and time.monotonic() < deadline:
        time.sleep(0.02)
    assert cam.finalized == ["e1"], "what was filmed so far is still finished as a clip"
    assert cam._recording is False


def test_leaving_the_loop_without_a_clip_does_nothing(tmp_path):
    cam = _Cam(tmp_path)
    cam._loop()
    assert cam.finalized == []


def test_a_recorder_stuck_on_a_silent_camera_is_ended(recorder, monkeypatch, tmp_path):
    monkeypatch.setattr(clip_mod._subprocess, "Popen", recorder)
    monkeypatch.setattr(clip_mod, "resolve_clip_max_seconds", lambda _cfg: 0)
    monkeypatch.setattr(clip_mod, "_RECORDER_GRACE_S", 0.1)
    cam = _Cam(tmp_path)

    assert cam._start_ffmpeg_recording(datetime(2026, 6, 1, 7, 0), {}) is True
    assert _ends(cam._ffmpeg_proc), "nothing ended the recorder at its wall-clock limit"


class _DarkCam(_Cam, CaptureMixin):
    """A camera whose light went off: grey frames only, real gates."""

    def __init__(self, root):
        super().__init__(root)
        self.cfg["frame_interval_ms"] = 50
        self.running = True
        self.lock = threading.Lock()
        self.detect_setup = types.SimpleNamespace(bottom_crop_px=0)
        self.connect_time = self.frame_ts = self._frame_interval_ema_ms = 0.0
        self._force_reconnect = False
        self._rtsp_opened_at = self._last_rtsp_success_ts = None
        self._error_streak = 0
        noise = np.random.default_rng(1).integers(60, 120, (360, 640, 1), dtype=np.uint8)
        self.grey = np.repeat(noise, 3, axis=2)
        self.recording_seen: list[bool] = []

    def _grab_frame(self):
        self.recording_seen.append(self._recording)
        if len(self.recording_seen) == 3:
            self.running = False
        return self.grey


@pytest.mark.parametrize(("age_s", "still_open"), [(300, False), (60, True)])
def test_a_clip_ends_although_every_frame_is_rejected(recorder, tmp_path, age_s, still_open):
    cam, proc = _DarkCam(tmp_path), recorder()
    assert not cam._is_frame_valid(cam.grey), "the premise: this frame never reaches the recorder"
    _open_clip(cam, proc, tmp_path)
    cam._rec_start_time = datetime.now() - timedelta(seconds=age_s)

    cam._loop()

    assert cam.recording_seen[-1] is still_open
