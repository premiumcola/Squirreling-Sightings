"""Sub-stream preview reader — PreviewMixin for CameraRuntime.

``_open_capture`` opens the camera's H.264 sub-stream into
``self.preview_cap``; ``_preview_loop`` here is its only reader and the
only writer of ``self._preview_frame``, which the dashboard snapshot and
``stream.mjpg`` prefer over the main-stream frames.
"""

from __future__ import annotations

import contextlib
import time

from ._consts import log_cam

# First pause after a failed sub-stream read; it grows by this much per
# consecutive failure up to the cap. A read that fails at once used to be
# retried with no pause at all, which pinned a core per camera.
_PREVIEW_FAIL_BACKOFF_S = 0.05
_PREVIEW_FAIL_BACKOFF_MAX_S = 1.0

# A sub-stream that has delivered nothing for this long is given up until
# the next main-stream reconnect reopens it. Until then its last frame would
# stay in _preview_frame and win over the live main-stream frames, so the
# dashboard showed a frozen picture while the camera was fine.
_PREVIEW_DEAD_AFTER_S = 10.0


class PreviewMixin:
    """Mixin for CameraRuntime: drains the sub-stream into _preview_frame."""

    def _preview_loop(self):
        """Dedicated thread: sole reader of self.preview_cap (sub-stream).
        Stores clean frames into self._preview_frame under self.lock.
        No other thread touches preview_cap or _preview_frame directly.
        """
        fails = 0
        fail_since = 0.0
        while self.running:
            with self._preview_cap_lock:
                cap = self.preview_cap
            if cap is None:
                time.sleep(0.5)
                continue
            try:
                with self._preview_cap_lock:
                    # Re-check under lock: cap may have been replaced during reconnect
                    cap = self.preview_cap
                    opened = cap is not None and cap.isOpened()
                    ok, frame = cap.read() if opened else (False, None)
                if not opened:
                    time.sleep(0.2)
                    continue
                if ok and frame is not None:
                    fails, fail_since = 0, 0.0
                    self._store_preview_frame(frame)
                    continue
                fails += 1
                fail_since = fail_since or time.time()
                if time.time() - fail_since >= _PREVIEW_DEAD_AFTER_S:
                    self._drop_dead_preview(cap)
                    fails, fail_since = 0, 0.0
                else:
                    time.sleep(min(_PREVIEW_FAIL_BACKOFF_MAX_S, _PREVIEW_FAIL_BACKOFF_S * fails))
            except Exception:
                time.sleep(0.2)

    def _store_preview_frame(self, frame) -> None:
        r = float(frame[:, :, 2].mean())
        b = float(frame[:, :, 0].mean())
        if r > b * 2.5 and r > 150:  # skip pink/artifact frames
            return
        h, w = frame.shape[:2]
        self._preview_resolution = f"{w}×{h}"
        with self.lock:
            self._preview_frame = frame
            # C41 · mirror of frame_ts on the main path.
            # Read by routes/coral_test_detection to gate
            # the sub-stream tier on freshness.
            self._preview_frame_ts = time.time()
        # Wetter-Sichtungen prebuffer hook — only spends CPU
        # on JPEG encoding when a WeatherService has actually
        # attached a buffer to this camera.
        if self.weather_prebuffer is not None:
            self.weather_prebuffer.push(frame)
        # Measure sub-stream FPS over a rolling 5s window
        self._preview_fps_frames += 1
        elapsed = time.time() - self._preview_fps_window_start
        if elapsed >= 5.0:
            self._preview_fps = round(self._preview_fps_frames / elapsed, 1)
            self._preview_fps_frames = 0
            self._preview_fps_window_start = time.time()

    def _drop_dead_preview(self, cap) -> None:
        """Give up a sub-stream that stopped delivering, so snapshots and
        stream.mjpg fall back to the live main-stream frames."""
        with self._preview_cap_lock:
            if self.preview_cap is not cap:
                return  # a reconnect already swapped in a fresh handle
            self.preview_cap = None
        with contextlib.suppress(Exception):
            cap.release()
        with self.lock:
            self._preview_frame = None
            self._preview_frame_ts = 0.0
        self._preview_fps = 0.0
        log_cam.warning(
            "[cam:%s] sub-stream sent no frame for %.0f s — preview uses the main "
            "stream until the next reconnect",
            self.camera_id,
            _PREVIEW_DEAD_AFTER_S,
        )
