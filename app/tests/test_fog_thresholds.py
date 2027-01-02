"""Fog only counts as fog inside sane limits.

The live box had ``vis_max_m: 999999`` and ``contrast_max: 1.0`` stored.
Both tests of the detector were then always true, so each 90 minute
cooldown ended in a "fog" clip while the visibility was above 13 km.
"""

from __future__ import annotations

import logging

import pytest

from app.weather_service._detection import DetectionMixin

OFF = {"vis_max_m": 999999, "contrast_max": 1.0}


class _Svc(DetectionMixin):
    def __init__(self, contrast: float):
        self.contrast = contrast

    def _average_frame_contrast(self):
        return self.contrast


def _fires(cfg: dict, visibility: float, contrast: float) -> bool:
    return _Svc(contrast)._detect_fog(cfg, {"visibility": visibility})[0]


@pytest.mark.parametrize(
    ("visibility", "contrast"),
    [(13_000, 0.1), (24_000, 0.45), (800, 0.45)],
    ids=["clear-air", "clear-day", "low-estimate-but-crisp-picture"],
)
def test_switched_off_thresholds_no_longer_fire_on_any_weather(visibility, contrast):
    assert not _fires(OFF, visibility, contrast)


def test_real_fog_still_fires_with_them():
    assert _fires(OFF, 300, 0.1)


def test_a_setting_inside_the_limits_is_used_as_stored():
    cfg = {"vis_max_m": 2000, "contrast_max": 0.2}
    assert _fires(cfg, 1900, 0.15)
    assert not _fires(cfg, 2100, 0.15)
    assert not _fires(cfg, 1900, 0.22)


def test_the_log_says_it_once_and_the_setting_is_untouched(caplog):
    cfg = dict(OFF)
    svc = _Svc(0.1)
    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            svc._detect_fog(cfg, {"visibility": 300})
    assert caplog.text.count("Nebel-Schwelle 999999 m") == 1
    assert cfg == OFF


def test_sane_settings_log_nothing(caplog):
    with caplog.at_level(logging.WARNING):
        _fires({}, 300, 0.1)
    assert caplog.text == ""
