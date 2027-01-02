"""A weather sighting is found by its file name, not by its stored id.

Live on 02.01.2027: twelve sun timelapses from April and May outlived
their 21 days. A boot migration had added the camera name to the files
but not to the ids, so the sweep removed „nothing on disk" every night
and counted it as removed (PF-78).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.weather_service._consts import SUN_SKIP_EVENT_TYPE
from app.weather_service._manifests import ManifestsMixin
from app.weather_service._retention import WeatherRetentionMixin

CAM = "cam1"
DIR = "sunrise_timelapse"


class _Svc(WeatherRetentionMixin, ManifestsMixin):
    """Just enough of WeatherService for the sweep."""

    def __init__(self, root, weather):
        self._root = root
        self.settings_store = SimpleNamespace(data={"weather": weather})

    def _sightings_dir(self):
        return self._root


def _sun(root, name, *, stored=None, age_days=60.0, size=5000, **fields):
    """A sunrise called ``name`` on disk whose JSON says ``stored``."""
    stored = stored or name
    d = root / "weather" / CAM / DIR
    d.mkdir(parents=True, exist_ok=True)
    entry = {
        "id": f"{CAM}__sun_timelapse_rise__{stored}",
        "event_type": "sun_timelapse",
        "sun_phase": "sunrise",
        "started_at": (datetime.now() - timedelta(days=age_days)).isoformat(timespec="seconds"),
        "clip_path": f"weather/{CAM}/{DIR}/{stored}.mp4",
        "thumb_path": f"weather/{CAM}/{DIR}/{stored}.jpg",
        **fields,
    }
    (d / f"{name}.json").write_text(json.dumps(entry), encoding="utf-8")
    (d / f"{name}.mp4").write_bytes(b"x" * size)
    (d / f"{name}.jpg").write_bytes(b"x")
    return d / f"{name}.json"


def _svc(tmp_path, **weather):
    return _Svc(tmp_path / "weather", weather={"sun_timelapses_keep_every_days": 0, **weather})


@pytest.mark.parametrize(
    ("name", "stored"),
    [
        ("2026-05-11_sunrise_nutbar", "2026-05-11_sunrise"),
        ("2026-05-12_sunrise_nutbar", "2026-05-12_sunrise_squirrel.Town_nutbar"),
        ("2026-05-13_sunrise_squirrel.Town", None),
    ],
)
def test_the_sweep_finds_a_video_whose_id_does_not_match(tmp_path, name, stored):
    manifest = _sun(tmp_path, name, stored=stored)
    qa = manifest.with_name(f"{name}.mp4.qa.json")
    qa.write_text("{}", encoding="utf-8")
    svc = _svc(tmp_path)
    assert svc._sweep_sighting_category("sun_timelapses", 21) == (1, 0)
    assert list(manifest.parent.iterdir()) == [], "no file of the sighting may stay behind"
    trashed = {p.name for p in (tmp_path / ".trash" / CAM / name).iterdir()}
    assert {f"{name}.mp4", f"{name}.json", f"{name}.jpg"} <= trashed
    assert svc._sweep_sighting_category("sun_timelapses", 21) == (0, 0)


def test_the_listing_hands_out_an_id_and_paths_that_work(tmp_path):
    name = "2026-05-12_sunrise_nutbar"
    manifest = _sun(tmp_path, name, stored="2026-05-12_sunrise_squirrel.Town_nutbar")
    svc = _svc(tmp_path)
    (item,) = svc.list_sightings()["items"]
    assert item["clip_path"] == f"weather/{CAM}/{DIR}/{name}.mp4"
    assert item["thumb_path"] == f"weather/{CAM}/{DIR}/{name}.jpg"
    assert svc.set_sighting_pinned(item["id"], True)
    assert json.loads(manifest.read_text(encoding="utf-8"))["pinned"] is True
    assert svc.delete_sighting(item["id"])
    assert not manifest.exists()


def test_a_matching_entry_is_listed_as_stored(tmp_path):
    _sun(tmp_path, "2026-05-12_sunrise_nutbar", clip_path="weather/elsewhere.mp4")
    (item,) = _svc(tmp_path).list_sightings()["items"]
    assert item["id"] == f"{CAM}__sun_timelapse_rise__2026-05-12_sunrise_nutbar"
    assert item["clip_path"] == "weather/elsewhere.mp4"


def test_sidecars_are_no_sightings_and_failure_notes_stay(tmp_path):
    manifest = _sun(tmp_path, "2026-05-12_sunrise_nutbar", age_days=1)
    orphan = manifest.with_name("2026-04-01_sunrise_nutbar.mp4.qa.json")
    orphan.write_text(json.dumps({"video": "weg.mp4", "quality_grade": "red"}), encoding="utf-8")
    note = manifest.with_name("2026-04-02_sunrise_nutbar_skip.json")
    note.write_text(
        json.dumps(
            {
                "id": f"{CAM}__{SUN_SKIP_EVENT_TYPE}__2026-04-02_sunrise_nutbar",
                "event_type": SUN_SKIP_EVENT_TYPE,
                "started_at": "2026-04-02T06:00:00",
            }
        ),
        encoding="utf-8",
    )
    svc = _svc(tmp_path)
    listed = svc.list_sightings()
    assert listed["total"] == 2
    assert listed["counts"]["sun_timelapse_rise"] == 1
    assert listed["counts"][SUN_SKIP_EVENT_TYPE] == 1
    assert svc._sweep_sighting_category("sun_timelapses", 21) == (0, 0)
    assert orphan.exists() and note.exists()
