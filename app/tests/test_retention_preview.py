"""Der Probelauf zählt, was die Frist nähme — und nimmt nichts.

„davor mach aber mal n auswertung … danach will ich dann die aussortierung
nach den neuen regeln fahren". Die Vorschau muss also genau die Menge
nennen, die `cleanup_old` danach wirklich in den Papierkorb legt.
"""

from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

import pytest
from flask import Flask

from app import app_state, maintenance
from app.retention_preview import preview_cleanup
from app.routes import retention_panel
from app.storage import EventStore
from app.storage_retention import cleanup_old


def _event(root, eid, *, days_old, species=None, cam="cam_a", size=1, labels=("motion",)):
    d = root / "motion_detection" / cam / "2026-08-01"
    d.mkdir(parents=True, exist_ok=True)
    payload = {"event_id": eid, "camera_id": cam, "labels": list(labels)}
    if species:
        payload["bird_species"] = species
        payload["time"] = f"2026-08-01T{int(eid[-2:]) % 24:02d}:00:00"
    jf = d / f"{eid}.json"
    jf.write_text(json.dumps(payload), encoding="utf-8")
    clip = d / f"{eid}.mp4"
    clip.write_bytes(b"x" * size)
    old = time.time() - days_old * 86400
    for p in (jf, clip):
        os.utime(p, (old, old))


def _files(root) -> set:
    return {p.name for p in (root / "motion_detection").rglob("*") if p.is_file()}


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setattr("app.storage_retention.keep_judged_events_enabled", lambda: False)
    monkeypatch.setattr(
        app_state,
        "settings",
        SimpleNamespace(
            data={"storage": {"bird_species_keep_clips": 10, "bird_species_keep_every_days": 0}}
        ),
    )
    monkeypatch.setattr(app_state, "base_cfg", {})
    for i in range(12):
        _event(tmp_path, f"elster_{i:02d}", days_old=90, species="Elster", size=100)
    _event(tmp_path, "motion_00", days_old=90, cam="cam_b", size=1000)
    _event(tmp_path, "motion_01", days_old=1, cam="cam_b")
    return tmp_path


def test_die_vorschau_bewegt_keine_datei(archive):
    before = _files(archive)
    preview_cleanup(EventStore(str(archive)), 7)
    assert _files(archive) == before


def test_die_vorschau_nennt_genau_was_die_frist_dann_nimmt(archive):
    store = EventStore(str(archive))
    summary = preview_cleanup(store, 7)

    retired = cleanup_old(store, retention_days=7)

    assert summary["retire"]["files"] == retired
    assert summary["retire"]["events"] == 3
    assert summary["per_species"] == {"Elster": 2, "ohne Art": 1}
    assert summary["per_camera"]["cam_b"]["bytes"] > summary["per_camera"]["cam_a"]["bytes"]
    assert summary["protected"]["proof"] == 10


def test_eine_andere_regel_laesst_sich_vorher_durchrechnen(archive):
    summary = preview_cleanup(EventStore(str(archive)), 7, keep=3)
    assert summary["keep"] == 3
    assert summary["per_species"]["Elster"] == 9


def test_voegel_ohne_art_stehen_als_eigene_gruppe(archive):
    """Kein Art-Beleg schützt sie — Roman soll sie vor dem Aussortieren sehen."""
    _event(archive, "vogel_00", days_old=90, labels=("bird",))
    summary = preview_cleanup(EventStore(str(archive)), 7)
    assert summary["per_species"]["Vogel ohne Art"] == 1
    assert summary["per_species"]["ohne Art"] == 1


def test_ein_fenster_unter_einem_tag_wird_abgelehnt(archive):
    with pytest.raises(ValueError):
        preview_cleanup(EventStore(str(archive)), 0)


def test_die_route_rechnet_mit_den_parametern(archive, monkeypatch):
    app = Flask(__name__)
    app.register_blueprint(retention_panel.bp)
    monkeypatch.setattr(app_state, "store", EventStore(str(archive)), raising=False)
    monkeypatch.setattr(maintenance, "resolve_retention_days", lambda override=None: 60)
    client = app.test_client()

    asked = client.get("/api/media/cleanup/preview?retention_days=7&keep=3").get_json()
    assert asked["ok"] and asked["retire"]["events"] == 10

    default = client.get("/api/media/cleanup/preview").get_json()
    assert default["retention_days"] == 60 and default["retire"]["events"] == 3

    assert client.get("/api/media/cleanup/preview?retention_days=0").status_code == 400
    assert len(_files(archive)) == 28
