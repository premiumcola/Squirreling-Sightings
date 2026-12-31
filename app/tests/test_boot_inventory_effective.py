"""Boot inventory must log the effective config, not config.yaml alone.

On 2026-12-31 the inventory read the bare config.yaml layer and logged
``bird_classifier: disabled`` and ``location: lat=—`` while settings.json
had both set and the classifier came up a minute later. During a
data-loss incident that read like lost settings and sent the diagnosis
the wrong way.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from app import app_state
from app.lifecycle import _emit_boot_inventory
from app.settings.store import SettingsStore

BASE = {
    "cameras": [],
    "server": {"host": "0.0.0.0", "port": 8099},
    "processing": {"bird_species": {"enabled": False, "model_path": "/m/bird.tflite"}},
}
USER = {
    "cameras": [],
    "server": {"location": {"lat": 0.5, "lon": 1.25, "elevation": 7}},
    "processing": {"bird_species": {"enabled": True}},
}


@pytest.fixture
def store(tmp_path: Path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(USER), encoding="utf-8")
    s = SettingsStore(path, BASE)
    monkeypatch.setattr(app_state, "settings", s)
    monkeypatch.setattr("shutil.which", lambda *_a, **_k: None)
    return s


def test_inventory_reports_settings_layer(store, tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="app.app.boot")
    _emit_boot_inventory(store.export_effective_config(BASE), tmp_path)
    text = caplog.text
    assert "bird_classifier: enabled" in text
    assert "location: lat=0.5, lon=1.25, elevation=7m" in text
    assert "location=0.5,1.25" in text


def test_server_passes_effective_config():
    src = (Path(__file__).resolve().parent.parent / "app" / "server.py").read_text("utf-8")
    assert "_emit_boot_inventory(settings.export_effective_config(base_cfg)" in src
