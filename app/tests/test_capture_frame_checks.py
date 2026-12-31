"""`_is_frame_valid` and `_is_frame_too_different` — the per-frame checks.

Both run on every full-resolution main-stream frame. They used int16
copies and numpy boolean chains; they now use cv2.absdiff, cv2.inRange
and cv2.countNonZero. The decision must not move, so this file keeps the
previous numpy implementation as a reference and checks agreement on
frames built to sit exactly on each threshold.
"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.camera_runtime._capture import CaptureMixin, _block_artifact_counts


class _Rt(CaptureMixin):
    camera_id = "cam_test"


_RT = _Rt()
_SHAPES = [(48, 64), (49, 65), (240, 320), (481, 641)]


def _reference_valid(frame) -> bool:
    """The numpy implementation the cv2 version replaced."""
    h, w = frame.shape[:2]
    if w < 64 or h < 48:
        return False
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    mean_val = float(np.mean(gray))
    if mean_val < 8 or mean_val > 250:
        return False
    b_ch, g_ch, r_ch = cv2.split(frame)
    mean_r = float(r_ch.mean())
    if mean_r > 180 and mean_r > float(g_ch.mean()) * 2:
        return False
    uniform = np.sum(
        (np.abs(r_ch.astype(np.int16) - g_ch.astype(np.int16)) < 10)
        & (np.abs(r_ch.astype(np.int16) - b_ch.astype(np.int16)) < 10)
    )
    if uniform > 0.4 * h * w:
        return False
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    hh, hw = h // 2, w // 2
    for qy, qx in [(0, 0), (0, hw), (hh, 0), (hh, hw)]:
        q = hsv[qy : qy + hh, qx : qx + hw]
        vivid = (q[:, :, 1] > 178) & (q[:, :, 2] > 127)
        pink = vivid & (q[:, :, 0] >= 135) & (q[:, :, 0] <= 165)
        if float(np.sum(pink)) / (hh * hw) > 0.60:
            return False
    low_var, total = _block_artifact_counts(gray)
    return not (total > 0 and low_var > total * 0.50)


def _scene(shape, seed):
    """Colourful noise: never R≈G≈B, no flat blocks, mean near 127."""
    rng = np.random.default_rng(seed)
    h, w = shape
    frame = np.empty((h, w, 3), np.uint8)
    frame[:, :, 0] = rng.integers(0, 256, (h, w))
    frame[:, :, 1] = rng.integers(0, 256, (h, w))
    frame[:, :, 2] = (frame[:, :, 1].astype(np.int16) + 100) % 256
    return frame


def _agree(frame) -> bool:
    got = _RT._is_frame_valid(frame)
    assert got == _reference_valid(frame)
    return got


@pytest.mark.parametrize("shape", _SHAPES)
def test_plain_scene_is_accepted_by_both(shape):
    assert _agree(_scene(shape, 1)) is True


@pytest.mark.parametrize("shape", _SHAPES)
@pytest.mark.parametrize("extra", [-1, 0, 1])
def test_uniform_pixel_share_flips_at_the_same_count(shape, extra):
    frame = _scene(shape, 2)
    h, w = shape
    n = int(0.4 * h * w) + extra
    rng = np.random.default_rng(3)
    idx = rng.choice(h * w, size=n, replace=False)
    flat = frame.reshape(-1, 3)
    grey = rng.integers(20, 236, n).astype(np.uint8)
    flat[idx] = np.stack([grey, grey, grey], axis=1)
    assert _agree(frame) is (extra <= 0)


def _fix_sum(levels, lo, hi, target):
    """Nudge `levels` (all within lo..hi) by ±1 until they sum to target."""
    diff = target - int(levels.sum())
    room = np.flatnonzero(levels < hi) if diff > 0 else np.flatnonzero(levels > lo)
    levels[room[: abs(diff)]] += 1 if diff > 0 else -1
    return levels


def _frame_on_grey_mean(shape, rg, lo, hi, mean):
    """R = G = rg, blue picked per pixel so the grey plane sums to mean·h·w."""
    ramp = np.stack([np.arange(256), np.full(256, rg), np.full(256, rg)], axis=-1)
    lut = cv2.cvtColor(ramp.astype(np.uint8)[None], cv2.COLOR_BGR2GRAY)[0]
    blue_for = np.array([np.flatnonzero(lut == k)[0] if k in lut else 0 for k in range(256)])
    h, w = shape
    grey = np.random.default_rng(6).integers(lo, hi + 1, h * w)
    grey = _fix_sum(grey, lo, hi, mean * h * w)
    frame = np.empty((h * w, 3), np.uint8)
    frame[:, 0] = blue_for[grey]
    frame[:, 1:] = rg
    frame = frame.reshape(h, w, 3)
    assert int(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).sum()) == mean * h * w
    return frame


# cv2.mean multiplies by 1/n; on these shapes it lands one ULP off the
# exact mean (7.999…, 250.000…03, 180.000…03), the numpy reference does not.
@pytest.mark.parametrize(
    ("shape", "rg", "lo", "hi", "mean"),
    [((48, 79), 0, 3, 13, 8), ((48, 66), 255, 247, 253, 250)],
)
def test_grey_mean_exactly_on_a_bound_is_kept(shape, rg, lo, hi, mean):
    assert _agree(_frame_on_grey_mean(shape, rg, lo, hi, mean)) is True


def test_red_mean_exactly_on_the_bound_is_kept():
    h, w = 48, 66
    rng = np.random.default_rng(7)
    frame = np.empty((h, w, 3), np.uint8)
    frame[:, :, 0] = rng.integers(0, 21, (h, w))  # B <= G: hue stays red-orange
    frame[:, :, 1] = rng.integers(20, 61, (h, w))
    frame[:, :, 2] = _fix_sum(rng.integers(130, 231, h * w), 130, 230, 180 * h * w).reshape(h, w)
    assert int(frame[:, :, 2].sum()) == 180 * h * w
    assert _agree(frame) is True


def _boundary_colours():
    """BGR colours whose HSV sits on each edge of the pink mask."""
    b, g, r = np.meshgrid(np.arange(256), np.arange(0, 256, 3), np.arange(0, 256, 3))
    bgr = np.stack([b, g, r], axis=-1).reshape(-1, 1, 3).astype(np.uint8)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    hh, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    picks = []
    for cond, pink in (
        ((hh == 134) & (s > 200) & (v > 200), False),
        ((hh == 135) & (s > 200) & (v > 200), True),
        ((hh == 165) & (s > 200) & (v > 200), True),
        ((hh == 166) & (s > 200) & (v > 200), False),
        ((hh == 150) & (s == 178) & (v > 200), False),
        ((hh == 150) & (s == 179) & (v > 200), True),
        ((hh == 150) & (s > 200) & (v == 127), False),
        ((hh == 150) & (s > 200) & (v == 128), True),
    ):
        hit = np.flatnonzero(cond)
        assert hit.size, "no colour on this mask edge"
        picks.append((tuple(int(c) for c in bgr[hit[0], 0]), pink))
    return picks


@pytest.mark.parametrize(("colour", "pink"), _boundary_colours())
def test_pink_quadrant_mask_edges_agree(colour, pink):
    frame = _scene((240, 320), 4)
    frame[:120, 160:] = colour
    assert _agree(frame) is not pink


@pytest.mark.parametrize("shape", [(240, 320), (241, 321)])
@pytest.mark.parametrize("extra", [0, 1])
def test_pink_quadrant_share_flips_at_the_same_count(shape, extra):
    frame = _scene(shape, 5)
    hh, hw = shape[0] // 2, shape[1] // 2
    n = int(0.60 * hh * hw) + extra
    frame[hh : hh + hh, :hw] = (0, 200, 100)  # green: no stray pink from the noise
    quad = frame[hh : hh + hh, :hw].reshape(-1, 3)
    quad[:n] = (200, 0, 200)  # magenta: H=150, S=255, V=200
    frame[hh : hh + hh, :hw] = quad.reshape(hh, hw, 3)
    assert _agree(frame) is (extra == 0)


def _reference_mad(a, b) -> float:
    return float(np.mean(np.abs(a.astype(np.int16) - b.astype(np.int16))))


@pytest.mark.parametrize("seed", range(4))
def test_mad_check_matches_the_int16_reference(seed):
    rng = np.random.default_rng(seed)
    a = rng.integers(0, 256, (97, 131, 3), dtype=np.uint8)
    b = rng.integers(0, 256, (97, 131, 3), dtype=np.uint8)
    assert float(np.mean(cv2.absdiff(a, b))) == _reference_mad(a, b)
    assert _RT._is_frame_too_different(a, b) is (_reference_mad(a, b) > 60)


def test_mad_check_threshold_is_strictly_above_60():
    prev = np.full((48, 64, 3), 100, np.uint8)
    at = prev - 60
    assert _RT._is_frame_too_different(at, prev) is False
    at[0, 0, 0] = 39  # one pixel 61 away lifts the mean above 60
    assert _RT._is_frame_too_different(at, prev) is True
    assert _RT._is_frame_too_different(prev[:, :32], prev) is False
    assert _RT._is_frame_too_different(prev, None) is False
