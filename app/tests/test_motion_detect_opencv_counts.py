"""`_motion_detect` counts and averages with OpenCV, not numpy.

Both frame means (brightness normalisation) and the changed-pixel
pre-check ran as numpy reductions over the full main-stream frame — about
1.6 ms per mean and 2.8 ms for `np.sum(thresh > 0)` at 2560x1440, every
motion frame. `cv2.sumElems` / `cv2.countNonZero` do the same in about
0.1 ms each. The sums are integer-exact, so the mean, the derived scale
and therefore every pixel of the normalised frame stay bit-identical;
these tests pin that against a numpy reference of the old code.
"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.camera_runtime import _motion
from app.camera_runtime._motion import MotionMixin

H, W = 360, 640
BLUR = 15


class _Cam(MotionMixin):
    """Minimal MotionMixin host — no camera, no capture, no threads."""

    def __init__(self, min_area=None):
        motion = {"enabled": True, "blur_size": BLUR}
        self.cfg = {"motion_enabled": True, "motion_sensitivity": 0.5}
        if min_area is not None:
            # Fixed floor: no sensitivity → min_area comes from processing;
            # a deaf wildlife floor keeps the pre-check on min_area alone.
            self.cfg = {"motion_enabled": True, "wildlife_motion_sensitivity": 0.1}
            motion["min_area"] = min_area
        self.global_cfg = {"processing": {"motion": motion}}
        self.prev_gray = None
        self._mask_image = None
        self._zone_image = None

    def _ensure_mask_image(self):
        pass

    def _ensure_zone_image(self):
        pass


def _gray(frame):
    return cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (BLUR, BLUR), 0)


def _reference_normalised(prev_gray, gray):
    """The previous numpy implementation of the brightness normalisation."""
    mean_prev = float(np.mean(prev_gray))
    mean_curr = float(np.mean(gray))
    if mean_curr > 1:
        scale = mean_prev / mean_curr
        if 0.5 < scale < 2.0:
            gray = np.clip(gray.astype(np.float32) * scale, 0, 255).astype(np.uint8)
    return gray


def _reference_changed(prev_frame, frame):
    prev_gray = _gray(prev_frame)
    gray = _reference_normalised(prev_gray, _gray(frame))
    _, thresh = cv2.threshold(cv2.absdiff(prev_gray, gray), 28, 255, cv2.THRESH_BINARY)
    return int(np.sum(cv2.dilate(thresh, None, iterations=2) > 0))


def _scene(seed, gain=1.0):
    rng = np.random.default_rng(seed)
    base = rng.integers(20, 200, (H, W, 3), dtype=np.uint8).astype(np.float32)
    return np.clip(base * gain, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
@pytest.mark.parametrize("gain", [0.6, 0.93, 1.0, 1.27, 1.9])
def test_brightness_normalisation_is_bit_identical(seed, gain):
    prev, cur = _scene(seed), _scene(seed + 100, gain)
    cam = _Cam()
    cam._motion_detect(prev)
    cam._motion_detect(cur)

    expected = _reference_normalised(_gray(prev), _gray(cur))
    assert np.array_equal(cam.prev_gray, expected)


def _with_blob(side):
    frame = np.zeros((H, W, 3), np.uint8)
    frame[100 : 100 + side, 200 : 200 + side] = 255
    return frame


@pytest.mark.parametrize("extra", [-1, 0, 1])
def test_precheck_gate_sits_on_the_exact_changed_pixel_count(monkeypatch, extra):
    """findContours runs iff changed pixels >= floor, to the pixel."""
    prev, cur = np.zeros((H, W, 3), np.uint8), _with_blob(20)
    changed = _reference_changed(prev, cur)
    assert 0 < changed < 2304, "must stay under the deaf wildlife floor (1 % of frame)"

    calls = []
    real = _motion.cv2.findContours
    monkeypatch.setattr(
        _motion.cv2, "findContours", lambda *a, **k: calls.append(1) or real(*a, **k)
    )
    cam = _Cam(min_area=changed + extra)
    cam._motion_detect(prev)
    cam._motion_detect(cur)

    assert bool(calls) is (extra <= 0)
