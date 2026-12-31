"""A sub-stream that stops delivering must neither spin nor freeze the preview.

``_preview_loop`` is the only reader of the camera's sub-stream. When
``read()`` failed while the handle still reported ``isOpened()`` — a
dropped RTSP session the FFmpeg backend answers at once — the loop
retried with no pause, pinning a core per camera. And the last good
frame stayed in ``_preview_frame``, which snapshots and ``stream.mjpg``
prefer over the live main-stream frames, so the dashboard showed a
frozen picture until the main stream happened to reconnect.

``_FakeCap`` below replays a scripted ``read()`` sequence; the clock is
fake so a ten-second outage runs in microseconds. Against the pre-fix
loop the first test hits the read cap with zero pauses and the handle
is never released.
"""

from __future__ import annotations

import logging
import threading
import types

import numpy as np
import pytest

from app.camera_runtime import _preview
from app.camera_runtime._preview import PreviewMixin

CAM = "reolink_rlc810a_einfahrt_31"

# Bounds every loop in this file so a regression fails instead of hanging.
READ_CAP = 2000


class _Clock:
    def __init__(self):
        self.t = 1_700_000_000.0
        self.sleeps = []

    def time(self):
        return self.t

    def sleep(self, dt):
        self.sleeps.append(dt)
        self.t += dt


class _FakeCap:
    def __init__(self, script, rt):
        self._script = script
        self._rt = rt
        self.reads = 0
        self.released = False

    def isOpened(self):
        return not self.released

    def read(self):
        self.reads += 1
        if self.reads >= READ_CAP:
            self._rt.running = False
        return self._script(self.reads)

    def release(self):
        self.released = True


class _Rt(PreviewMixin):
    def __init__(self, clock):
        self.camera_id = CAM
        self.running = True
        self.lock = threading.Lock()
        self._preview_cap_lock = threading.Lock()
        self.preview_cap = None
        self._preview_frame = None
        self._preview_frame_ts = 0.0
        self._preview_resolution = ""
        self._preview_fps = 0.0
        self._preview_fps_frames = 0
        self._preview_fps_window_start = clock.t
        self.weather_prebuffer = None


@pytest.fixture
def rig(monkeypatch):
    clock = _Clock()
    rt = _Rt(clock)

    def sleep(dt):
        # The loop parks on a None handle; that is the end of the scenario.
        if rt.preview_cap is None:
            rt.running = False
        clock.sleep(dt)

    monkeypatch.setattr(_preview, "time", types.SimpleNamespace(time=clock.time, sleep=sleep))
    return rt, clock


def _grey(value=90):
    return np.full((36, 64, 3), value, np.uint8)


def test_failing_reads_back_off_then_drop_the_handle(rig, caplog):
    rt, clock = rig
    rt._preview_frame = _grey()  # the last good frame before the outage
    cap = _FakeCap(lambda n: (False, None), rt)
    rt.preview_cap = cap

    with caplog.at_level(logging.WARNING):
        rt._preview_loop()

    # ~20 paced retries over ten seconds instead of a hot spin.
    assert cap.reads < 50
    assert all(dt > 0 for dt in clock.sleeps)
    assert rt.preview_cap is None
    assert cap.released
    # Snapshots fall back to the main stream instead of the frozen frame.
    assert rt._preview_frame is None
    assert any(f"[cam:{CAM}] sub-stream" in r.getMessage() for r in caplog.records)


def test_short_hiccups_keep_the_handle(rig):
    rt, _ = rig
    frame = _grey()
    # Five failed reads, then a frame — over and over, until READ_CAP.
    cap = _FakeCap(lambda n: (True, frame) if n % 6 == 0 else (False, None), rt)
    rt.preview_cap = cap

    rt._preview_loop()

    assert cap.reads >= READ_CAP
    assert rt.preview_cap is cap
    assert not cap.released
    assert rt._preview_frame is frame


def test_pink_frames_are_not_stored(rig):
    rt, _ = rig
    pink = np.zeros((36, 64, 3), np.uint8)
    pink[:, :, 2] = 230
    cap = _FakeCap(lambda n: (True, pink), rt)
    rt.preview_cap = cap

    rt._preview_loop()

    assert rt._preview_frame is None


def test_drop_leaves_a_handle_a_reconnect_swapped_in(rig):
    rt, _ = rig
    old = _FakeCap(lambda n: (False, None), rt)
    fresh = _FakeCap(lambda n: (True, _grey()), rt)
    rt.preview_cap = fresh
    rt._preview_frame = _grey()

    rt._drop_dead_preview(old)

    assert rt.preview_cap is fresh
    assert not fresh.released
    assert rt._preview_frame is not None
