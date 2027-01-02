"""Ein Sonnenauf- und ein Sonnenuntergang je Woche bleiben.

Roman, 02.01.2027: „Ich will von den sonnenaufgang wie von vögeln zu
jeder jahreszeit drin haben also nicht nur 30 tage und dann weg".
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.settings._consts import WEATHER_RETENTION_DEFAULTS
from app.weather_service._manifests import ManifestsMixin
from app.weather_service._retention import WeatherRetentionMixin

#: A Monday far outside every window.
MONDAY = datetime(2026, 5, 4, 6, 0)


class _Svc(WeatherRetentionMixin, ManifestsMixin):
    """Just enough of WeatherService for the sweep."""

    def __init__(self, root, weather):
        self._root = root
        self.settings_store = SimpleNamespace(data={"weather": weather})

    def _sightings_dir(self):
        return self._root


def _sun(root, day, *, cam="cam1", phase="sunrise", size=5000, **fields):
    started = MONDAY + timedelta(days=day)
    name = f"{started:%Y-%m-%d}_{phase}_{cam}"
    d = root / "weather" / cam / f"{phase}_timelapse"
    d.mkdir(parents=True, exist_ok=True)
    entry = {
        "id": f"{cam}__sun_timelapse_{'rise' if phase == 'sunrise' else 'set'}__{name}",
        "event_type": "sun_timelapse",
        "sun_phase": phase,
        "started_at": started.isoformat(timespec="seconds"),
        **fields,
    }
    (d / f"{name}.json").write_text(json.dumps(entry), encoding="utf-8")
    (d / f"{name}.mp4").write_bytes(b"x" * size)
    return d / f"{name}.json"


def _sweep(tmp_path, **weather):
    return _Svc(tmp_path / "weather", weather=weather)._sweep_sighting_category(
        "sun_timelapses", 21
    )


def test_the_best_video_of_each_week_stays(tmp_path):
    small, big, next_week = (
        _sun(tmp_path, 0, size=2000),
        _sun(tmp_path, 6, size=9000),
        _sun(tmp_path, 7, size=1500),
    )
    assert _sweep(tmp_path) == (1, 0)
    assert not small.exists()
    assert big.exists() and next_week.exists()


def test_camera_and_phase_each_keep_their_own(tmp_path):
    kept = [
        _sun(tmp_path, 0, cam=cam, phase=phase)
        for cam in ("cam1", "cam2")
        for phase in ("sunrise", "sunset")
    ]
    assert _sweep(tmp_path) == (0, 0)
    assert all(p.exists() for p in kept)


def test_a_broken_video_never_takes_the_slot(tmp_path):
    broken, good = _sun(tmp_path, 0, size=258), _sun(tmp_path, 1, size=2000)
    assert _sweep(tmp_path) == (1, 0)
    assert good.exists() and not broken.exists()


def test_a_scheduled_run_beats_a_test_run(tmp_path):
    test_run, real = _sun(tmp_path, 0, size=9000, is_test=True), _sun(tmp_path, 1, size=2000)
    _sweep(tmp_path)
    assert real.exists() and not test_run.exists()


def test_a_pinned_video_is_the_one_of_its_week(tmp_path):
    pinned, other = _sun(tmp_path, 0, size=2000, pinned=True), _sun(tmp_path, 1, size=9000)
    assert _sweep(tmp_path) == (1, 1)
    assert pinned.exists() and not other.exists()


def test_running_every_night_keeps_one_for_every_week_of_the_year(tmp_path):
    videos = [_sun(tmp_path, day, size=2000 + day % 7) for day in range(0, 140)]
    _sweep(tmp_path)
    assert _sweep(tmp_path) == (0, 0), "a second run must not thin out further"
    assert sum(p.exists() for p in videos) == 20


def test_zero_switches_the_rule_off(tmp_path):
    video = _sun(tmp_path, 0)
    assert _sweep(tmp_path, sun_timelapses_keep_every_days=0) == (1, 0)
    assert not video.exists()


@pytest.mark.parametrize("value", [None, "viele", ""])
def test_an_unreadable_setting_means_the_default_not_nothing(tmp_path, value):
    svc = _Svc(tmp_path, weather={"sun_timelapses_keep_every_days": value})
    assert (
        svc._sun_keep_every_days() == WEATHER_RETENTION_DEFAULTS["sun_timelapses_keep_every_days"]
    )
