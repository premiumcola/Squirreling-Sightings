"""PF-01 · a clip ends at ``clip_max`` even while the motion goes on.

Only the no-motion arm of the recording state machine used to check the
clip's length, so a long visit recorded one ever-growing file until the
motion paused. Now the motion arm cuts at the cap and opens a follow-up
clip on the same tick — „Folge-Clip sofort" (Roman, 31.12.2026).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

import app.camera_runtime._recording_step as step_mod
from app.camera_runtime._motion import MotionMixin
from app.camera_runtime._recording._ffmpeg_clip import FfmpegClipMixin
from app.camera_runtime._recording_step import RecordingStepMixin
from app.detectors._types import Detection

T0 = datetime(2026, 6, 1, 7, 0, 0)


class _Store:
    def get_event(self, _cam, _eid):
        return {}

    def update_event(self, _cam, _eid, _ev):
        return None


class _Cam(RecordingStepMixin, MotionMixin):
    def __init__(self, clip_max: int):
        self.camera_id = "acme_cam_garden_113"
        self.cfg = {"armed": True, "alarm_profile": "soft"}
        self.global_cfg = {"processing": {"clip_max_duration_s": clip_max, "post_motion_tail_s": 3}}
        self.store = _Store()
        self.person_registry = None
        self.recent_detections = []
        self.last_event_at = datetime(2025, 1, 1)
        self.event_counter_today = 0
        self._recording = False
        self._clip_tally = None
        self._rec_event_meta = None
        self._rec_start_time = None
        self._last_motion_ts = None
        self._rec_frames = []
        self._rec_corrupt_frames = 0
        self._ffmpeg_proc = None
        self._pre_buffer = []
        self.motion_preroll = None
        self._main_fps = 10.0
        self.finalized: list[dict] = []

    def _finalize_motion_clip(self, _frames, meta, _fps):
        self.finalized.append(meta)


def _tick(cam, monkeypatch, at: datetime, *, motion: bool, cooldown: int = 0) -> None:
    monkeypatch.setattr(step_mod, "_FFMPEG_AVAILABLE", False)
    monkeypatch.setattr(step_mod.threading, "Thread", _InlineThread)
    cam._rtsp_recording_step(
        proc_frame=np.zeros((8, 8, 3), dtype=np.uint8),
        now_dt=at,
        has_motion=motion,
        labels=["bird"] if motion else [],
        detections=[Detection("bird", 0.8, (10, 10, 40, 40))] if motion else [],
        drawn=None,
        effective_bbox=None,
        cooldown=cooldown,
    )


class _InlineThread:
    """Runs the finaliser on the calling thread so the test can read it."""

    def __init__(self, target, args=(), daemon=None):
        self._target, self._args = target, args

    def start(self):
        self._target(*self._args)


def test_continuous_motion_is_cut_into_clips_of_clip_max(monkeypatch):
    cam = _Cam(clip_max=10)
    for s in range(26):
        _tick(cam, monkeypatch, T0 + timedelta(seconds=s), motion=True)

    assert len(cam.finalized) == 2, "26 s of motion at a 10 s cap is two closed clips"
    assert cam._recording is True, "the third clip is still open"
    assert cam._rec_start_time == T0 + timedelta(seconds=20)


def test_each_follow_up_points_back_at_the_clip_it_continues(monkeypatch):
    cam = _Cam(clip_max=10)
    for s in range(21):
        _tick(cam, monkeypatch, T0 + timedelta(seconds=s), motion=True)

    first, second = cam.finalized
    assert "continues_event_id" not in first
    assert second["continues_event_id"] == first["event_id"]
    assert cam._rec_event_meta["continues_event_id"] == second["event_id"]


def test_the_follow_up_ignores_the_event_cooldown(monkeypatch):
    """The scene never ended, so the cooldown between events does not
    apply — without this a cooldown longer than the cap leaves a gap."""
    cam = _Cam(clip_max=10)
    for s in range(12):
        _tick(cam, monkeypatch, T0 + timedelta(seconds=s), motion=True, cooldown=60)

    assert len(cam.finalized) == 1
    assert cam._recording is True
    assert cam._rec_start_time == T0 + timedelta(seconds=10)


def test_the_follow_up_still_ends_on_its_own_tail(monkeypatch):
    """The cut clears the motion stamp with the rest of the clip state;
    the follow-up must get it back, or its first quiet tick would read
    „no motion since forever" and close it on the spot."""
    cam = _Cam(clip_max=10)
    for s in range(11):
        _tick(cam, monkeypatch, T0 + timedelta(seconds=s), motion=True)
    _tick(cam, monkeypatch, T0 + timedelta(seconds=11), motion=False)
    assert cam._recording is True, "one quiet second is inside the 3 s tail"

    _tick(cam, monkeypatch, T0 + timedelta(seconds=14), motion=False)
    assert cam._recording is False
    assert len(cam.finalized) == 2


def test_a_short_visit_is_one_clip(monkeypatch):
    cam = _Cam(clip_max=10)
    for s in range(5):
        _tick(cam, monkeypatch, T0 + timedelta(seconds=s), motion=True)
    _tick(cam, monkeypatch, T0 + timedelta(seconds=8), motion=False)

    assert len(cam.finalized) == 1
    assert "continues_event_id" not in cam.finalized[0]


def test_the_recorder_ends_itself_shortly_after_clip_max(monkeypatch, tmp_path):
    """Safety net for a stalled capture loop: ffmpeg's own `-t`."""
    import app.camera_runtime._recording._ffmpeg_clip as clip_mod

    seen: list[list[str]] = []

    def _popen(cmd, **_kw):
        seen.append(cmd)
        raise FileNotFoundError

    monkeypatch.setattr(clip_mod._subprocess, "Popen", _popen)

    class _Rec(FfmpegClipMixin):
        camera_id = "acme_cam_garden_113"
        cfg = {"rtsp_url": "rtsp://cam.lan/main"}
        global_cfg = {
            "processing": {"clip_max_duration_s": 90},
            "storage": {"root": str(tmp_path)},
        }

    assert _Rec()._start_ffmpeg_recording(T0, {}) is False
    cmd = seen[0]
    assert cmd[cmd.index("-t") + 1] == "105"
    assert cmd.index("-t") < cmd.index(next(a for a in cmd if a.endswith(".raw.mp4")))


def test_the_recording_stub_carries_the_link(monkeypatch):
    """The ffmpeg path writes its event as a stub at clip start and
    finalises it in place — the link must be in that first write."""
    written: list[dict] = []

    class _Rec(FfmpegClipMixin):
        camera_id = "acme_cam_garden_113"
        cfg: dict = {}
        store = type("S", (), {"add_event": lambda _s, _c, ev: written.append(ev)})()

        def _build_recording_settings_snapshot(self):
            return {}

        def _build_provenance_snapshot(self):
            return {}

    meta = {
        "after_hours": False,
        "alarm_level": "info",
        "labels": ["bird"],
        "top_label": "bird",
        "bird_species": None,
        "cat_name": None,
        "person_name": None,
        "whitelisted": False,
        "detections": [],
    }
    _Rec()._write_recording_event_stub("e2", {**meta, "continues_event_id": "e1"}, T0)
    _Rec()._write_recording_event_stub("e3", meta, T0)

    assert written[0]["continues_event_id"] == "e1"
    assert "continues_event_id" not in written[1], "a first clip keeps the old shape"
