"""Sonnenvideos nach dem goldenen Licht im Bild bewerten.

Roman, 02.01.2027: „Kannst du irgendwas bauen um die qualität des
sonnenaufgang videos zu bewerten also ist ein schöner sonnenaufgang
untergang überhaupt drauf - goldene stunde?!".
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from app.weather_service import _sun_light as sl
from app.weather_service._manifests import ManifestsMixin
from app.weather_service._retention import WeatherRetentionMixin

GREY = (150, 150, 150)
GOLD = (60, 150, 230)  # BGR
GRASS = (70, 160, 90)
LAMP = (90, 200, 255)


def _frame(base=GREY, patch=None, share=0.05):
    """A 256x144 picture with ``share`` of it painted in ``patch``."""
    img = np.full((144, 256, 3), base, np.uint8)
    if patch is not None:
        rows = 120
        img[12 : 12 + rows, : max(1, round(share * 256))] = patch
    return img


def _rate(frames, window_min=75):
    last = max(1, len(frames) - 1)
    return sl.rate_light([(i / last, f) for i, f in enumerate(frames)], window_min)


def test_golden_light_is_found_with_its_moment_and_length():
    frames = [_frame() for _ in range(75)]
    frames[50:60] = [_frame(patch=GOLD)] * 10
    light = _rate(frames)
    assert light["level"] == "golden" and light["rating"] == 100
    assert 50 / 74 <= light["best_at"] <= 59 / 74
    assert 8 <= light["minutes"] <= 12


@pytest.mark.parametrize("base", [GREY, GRASS, (255, 255, 255)])
def test_grey_sky_green_meadow_and_white_sky_are_not_golden(base):
    light = _rate([_frame(base)] * 20)
    assert (light["level"], light["rating"]) == ("plain", 0)
    assert "minutes" not in light


def test_a_little_gold_is_a_hint():
    light = _rate([_frame(patch=GOLD, share=0.004)] * 20)
    assert light["level"] == "hint"


def test_a_lamp_at_night_is_not_a_sunset():
    assert _rate([_frame((12, 12, 12), LAMP)] * 20)["level"] == "plain"


def test_one_odd_frame_never_makes_a_sunset():
    frames = [_frame() for _ in range(20)]
    frames[7] = _frame(patch=GOLD)
    assert _rate(frames)["level"] == "plain"


def test_a_smeared_frame_does_not_count_even_when_it_lasts():
    smeared = _frame(patch=GOLD)
    smeared[20:60, 100:140] = (255, 60, 20)  # glaring blue, as decoders paint it
    assert _rate([_frame()] * 5 + [smeared] * 5)["level"] == "plain"


def test_too_few_frames_are_unknown_not_bad():
    light = _rate([_frame(patch=GOLD)] * 2)
    assert (light["level"], light["rating"]) == ("unknown", None)


def test_score_follows_the_picture_and_only_then_the_clouds():
    assert sl.light_score({"rating": 100}, 100) == 1.0
    assert sl.light_score({"rating": 0}, 0) == 0.5
    assert sl.light_score({"rating": None}, 20) == 0.9
    assert sl.light_score({"rating": None}, None) == 0.6


def _stills(tmp_path, frames):
    paths = []
    for i, frame in enumerate(frames):
        paths.append(tmp_path / f"{i:04d}.jpg")
        cv2.imwrite(str(paths[-1]), cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_NEAREST))
    return paths


def test_the_preview_shows_the_golden_moment(tmp_path):
    frames = [_frame() for _ in range(20)]
    frames[14:17] = [_frame(patch=GOLD)] * 3
    images = _stills(tmp_path, frames)
    light = sl.rate_images(images, 75)
    assert light["level"] == "golden"
    assert sl.best_image(images, light) in images[14:17]


def test_without_gold_the_preview_stays_the_middle(tmp_path):
    images = _stills(tmp_path, [_frame()] * 9)
    assert sl.best_image(images, sl.rate_images(images, 75)) == images[4]


def test_unreadable_stills_never_raise(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"no picture")
    light = sl.rate_images([tmp_path / "a.jpg"], 75)
    assert light["level"] == "unknown"
    assert sl.best_image([tmp_path / "a.jpg"], light) == tmp_path / "a.jpg"
    assert sl.rate_images([], 75)["level"] == "unknown"


# ── the nightly run ──────────────────────────────────────────────────


class _Svc(WeatherRetentionMixin, ManifestsMixin):
    def __init__(self, root):
        self._root = root
        self.settings_store = SimpleNamespace(data={"weather": {}})

    def _sightings_dir(self):
        return self._root


def _video(root, day, frames=None, pad=0, **fields):
    d = root / "cam1" / "sunset_timelapse"
    d.mkdir(parents=True, exist_ok=True)
    name = f"2026-05-{day:02d}_sunset_cam1"
    entry = {
        "id": f"cam1__sun_timelapse_set__{name}",
        "event_type": "sun_timelapse",
        "sun_phase": "sunset",
        "started_at": f"2026-05-{day:02d}T20:30:00",
        "window_min": 75,
        "score": 0.9,
        "api_snapshot": {"cloud_cover": 100},
        **fields,
    }
    (d / f"{name}.json").write_text(json.dumps(entry), encoding="utf-8")
    mp4 = d / f"{name}.mp4"
    if frames is None:
        mp4.write_bytes(b"x" * 5000)
        return d / f"{name}.json"
    out = cv2.VideoWriter(str(mp4), cv2.VideoWriter_fourcc(*"mp4v"), 15, (256, 144))
    for frame in frames:
        out.write(frame)
    out.release()
    # Trailing bytes: a bigger file without a better picture.
    with mp4.open("ab") as fh:
        fh.write(b"\0" * pad)
    return d / f"{name}.json"


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_existing_videos_are_rated_once_and_keep_their_other_fields(tmp_path, monkeypatch):
    golden = _video(tmp_path, 4, [_frame(patch=GOLD)] * 12, pinned=True)
    svc = _Svc(tmp_path)
    svc._rate_sun_videos()
    entry = _read(golden)
    assert entry["light"]["level"] == "golden"
    assert entry["score"] == entry["severity"] == 1.0
    assert entry["pinned"] is True and entry["api_snapshot"] == {"cloud_cover": 100}

    def _never(*_):
        raise AssertionError("rated twice")

    monkeypatch.setattr(sl, "rate_manifest", _never)
    svc._rate_sun_videos()


def test_a_video_nobody_can_read_is_not_tried_again_every_night(tmp_path):
    broken = _video(tmp_path, 4)
    svc = _Svc(tmp_path)
    svc._rate_sun_videos()
    first = _read(broken)
    assert first["light"] == {"v": sl.LIGHT_VERSION, "rating": None, "level": "unknown"}
    assert first["score"] == 0.5, "the cloud cover answers instead"
    assert sl.rate_missing([(broken, first)]) == 0


def test_the_golden_evening_of_the_week_stays_not_the_largest_file(tmp_path):
    golden = _video(tmp_path, 4, [_frame(patch=GOLD)] * 12)
    grey = _video(tmp_path, 5, [_frame()] * 12, pad=400_000)
    unreadable = _video(tmp_path, 6)
    svc = _Svc(tmp_path)
    svc._rate_sun_videos()
    svc._sweep_sighting_category("sun_timelapses", 21)
    assert golden.exists()
    assert not grey.exists() and not unreadable.exists()
