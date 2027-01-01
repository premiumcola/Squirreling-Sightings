"""A dull winter day is not a broken picture.

On 2027-01-01 both garden cameras lost most of their afternoon: the sunset
timelapse kept 4 of 80 frames. Three checks mistook scenery for decoder
damage — an overcast scene for grey noise, a lawn under bare trees for a
colour band, grass in the foreground for a torn strip. Each scene here is
built to the values measured on the real frames, and each has a damaged
twin that must still be rejected."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.frame_helpers import (
    DAY_PROFILE,
    TWILIGHT_PROFILE,
    is_horizontal_anomaly_band,
    is_valid_frame,
)
from app.frame_helpers._anomaly_bands import _chroma_anomaly_band, _row_delta_anomaly_band

H, W = 720, 1280
PROFILES = pytest.mark.parametrize("profile", [DAY_PROFILE, TWILIGHT_PROFILE], ids=lambda p: p.name)


def _textured(h: int, rng, *, bgr, amp: float) -> np.ndarray:
    """A surface in one colour whose brightness varies, like grass or bark."""
    light = np.zeros((h, W), np.float32)
    for size in (1.2, 9.0):  # blades and tufts
        layer = cv2.GaussianBlur(rng.normal(0, 1, (h, W)).astype(np.float32), (0, 0), size)
        light += layer / float(layer.std())
    light = 1.0 + amp * light / float(light.std())
    return np.clip(np.array(bgr, np.float32) * light[..., None], 0, 255)


def _garden(*, trees=(46, 52, 56), lawn=(70, 84, 82), seed=1) -> np.ndarray:
    """Overcast sky, bare trees, lawn from 47 % down."""
    rng = np.random.default_rng(seed)
    sky, mid = int(H * 0.30), int(H * 0.47)
    img = np.empty((H, W, 3), np.float32)
    clouds = cv2.GaussianBlur(rng.normal(0, 1, (sky, W)).astype(np.float32), (0, 0), 25)
    img[:sky] = (224 + 14 * clouds / float(clouds.std()))[..., None]
    img[sky:mid] = _textured(mid - sky, rng, bgr=trees, amp=0.30)
    img[mid:] = _textured(H - mid, rng, bgr=lawn, amp=0.22)
    img += rng.normal(0, 2, (H, W, 1))  # grain: the camera smooths colour noise away
    return np.clip(img, 0, 255).astype(np.uint8)


def _tear(img: np.ndarray, top: float, height: float, seed=9) -> np.ndarray:
    """Overwrite rows with what a lost slice leaves: blocks in any colour."""
    rng = np.random.default_rng(seed)
    y0, rows = int(H * top), int(H * height)
    blocks = rng.integers(0, 256, (rows // 8 + 1, W // 16, 3)).astype(np.uint8)
    out = img.copy()
    out[y0 : y0 + rows] = np.repeat(np.repeat(blocks, 8, axis=0), 16, axis=1)[:rows]
    return out


@PROFILES
def test_overcast_garden_is_kept(profile):
    img = _garden()
    assert 100 <= img.mean() <= 160, "the scene must sit in the mid-luma band"
    assert is_valid_frame(img, profile=profile) == (True, "")


@PROFILES
def test_green_lawn_under_bare_trees_is_kept(profile):
    img = _garden(lawn=(48, 96, 62))
    hsv = cv2.cvtColor(img[int(H * 0.5) :], cv2.COLOR_BGR2HSV)
    assert np.median(hsv[..., 0]) > 40, "the lawn must lie outside the lamp hues"
    assert np.median(hsv[..., 1]) > 60, "the lawn must count as saturated"
    assert is_valid_frame(img, profile=profile) == (True, "")


@PROFILES
@pytest.mark.parametrize("top", [0.10, 0.36, 0.60, 0.90])
def test_torn_strip_in_the_same_garden_is_rejected(profile, top):
    ok, reason = is_valid_frame(_tear(_garden(), top, 0.08), profile=profile)
    assert not ok
    assert reason.startswith(("horizontal_anomaly_band", "bottom_strip_")), reason


def test_lawn_does_not_hide_a_torn_strip_in_the_sky():
    """The lawn is the longer run; stopping at it would miss the strip."""
    band = _chroma_anomaly_band(_tear(_garden(lawn=(48, 96, 62)), 0.10, 0.08))
    assert band is not None
    assert band[0] < H * 0.2


def test_grass_growing_coarser_towards_the_camera_is_kept():
    rng = np.random.default_rng(4)
    amp = np.ones(H)
    near = int(H * 0.88)
    amp[near - 60 :] = np.minimum(1.0 + np.arange(H - near + 60) / 20.0, 5.0)
    img = np.clip(110 + rng.normal(0, 1, (H, W)) * 6 * amp[:, None], 0, 255).astype(np.uint8)
    assert _row_delta_anomaly_band(img, min_z=0.0) is None
    assert is_horizontal_anomaly_band(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)) == (False, "")


def test_grey_torn_strip_is_still_seen_by_the_row_check():
    img = np.full((H, W), 110, np.uint8)
    img[500:570] = np.random.default_rng(5).integers(0, 256, (70, W))
    assert _row_delta_anomaly_band(img) is not None


@PROFILES
def test_grey_macroblock_noise_is_still_rejected(profile):
    blocks = np.random.default_rng(6).integers(80, 180, (H // 16, W // 16)).astype(np.uint8)
    grey = np.repeat(np.repeat(blocks, 16, axis=0), 16, axis=1)
    ok, reason = is_valid_frame(cv2.cvtColor(grey, cv2.COLOR_GRAY2BGR), profile=profile)
    assert not ok
    assert reason.startswith(("grey_toned", "dead_area")), reason
