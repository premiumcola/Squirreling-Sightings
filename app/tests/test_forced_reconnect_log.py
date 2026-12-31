"""The forced-reconnect warning reports the stale streak that caused it.

The main loop cleared ``_stale_streak`` before logging it, so every
"forced reconnect — stale-feed recovery" line said ``stale_streak=0``,
even when the timelapse watchdog had just counted 15 stale intervals.
"""

import logging
import types

from app.camera_runtime import _main_loop
from app.camera_runtime._main_loop import MainLoopMixin
from app.camera_runtime._recording_step import RecordingStepMixin


class _NoThread:
    def __init__(self, *a, **kw):
        pass

    def start(self):
        pass


class _Cap:
    released = False

    def release(self):
        self.released = True


class _Cam(MainLoopMixin, RecordingStepMixin):
    camera_id = "cam_test"
    cfg = {"rtsp_url": "rtsp://192.0.2.10/stream"}
    global_cfg: dict = {}

    def __init__(self):
        self.running = True
        self._recording = False
        self._force_reconnect = True
        self._stale_streak = 15
        self.frame_ts = 0.0
        self.capture = _Cap()
        self._reconnect_count = 0
        self._reconnect_log = []

    def _reconnect_count_24h(self):
        return len(self._reconnect_log)


def test_forced_reconnect_logs_the_streak_before_clearing_it(monkeypatch, caplog):
    cam = _Cam()
    cap = cam.capture

    def _sleep(_s):
        cam.running = False

    fake_time = types.SimpleNamespace(time=lambda: 1000.0, sleep=_sleep)
    monkeypatch.setattr(_main_loop, "time", fake_time)
    monkeypatch.setattr(_main_loop, "threading", types.SimpleNamespace(Thread=_NoThread))

    with caplog.at_level(logging.WARNING):
        cam._loop()

    lines = [r.getMessage() for r in caplog.records if "forced reconnect" in r.getMessage()]
    assert len(lines) == 1
    assert "stale_streak=15" in lines[0]
    assert cam._stale_streak == 0
    assert cap.released and cam.capture is None
    assert cam._reconnect_count == 1
