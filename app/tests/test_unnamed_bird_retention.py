"""Vögel ohne erkannte Art laufen auf einer eigenen, kürzeren Frist.

„die können früher weg! - sagen wir 60 tage - ich muss die halt davor
einsortieren" (Roman, 31.12.2026). Kein Art-Beleg schützt sie, also
gehen sie nach 60 Tagen — aber erst, wenn die kürzere Frist im Panel
gespeichert wurde, wie jede andere Verkürzung auch. Wer einsortiert
(Art oder Bestätigung), nimmt den Clip aus dieser Gruppe.
"""

from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

import pytest

from app import app_state
from app.retention_catalog import acknowledge_payload
from app.retention_preview import preview_cleanup
from app.storage import EventStore
from app.storage_retention import UNNAMED_BIRD_KEY, cleanup_old


def _event(root, eid, *, days_old, labels=("bird",), **extra):
    d = root / "motion_detection" / "cam_a" / "2026-08-01"
    d.mkdir(parents=True, exist_ok=True)
    payload = {"event_id": eid, "camera_id": "cam_a", "labels": list(labels), **extra}
    jf = d / f"{eid}.json"
    jf.write_text(json.dumps(payload), encoding="utf-8")
    clip = d / f"{eid}.mp4"
    clip.write_bytes(b"x")
    old = time.time() - days_old * 86400
    for p in (jf, clip):
        os.utime(p, (old, old))


def _ids(root) -> set:
    return {p.name.split(".")[0] for p in (root / "motion_detection").rglob("*.json")}


@pytest.fixture
def archive(tmp_path, monkeypatch):
    runtime: dict = {}
    monkeypatch.setattr(
        app_state,
        "settings",
        SimpleNamespace(
            data={"storage": {"retention_unnamed_bird_days": 60}},
            runtime_get=lambda key, default=None: runtime.get(key, default),
            runtime_set=runtime.__setitem__,
        ),
        raising=False,
    )
    monkeypatch.setattr(app_state, "base_cfg", {}, raising=False)
    _event(tmp_path, "vogel_alt", days_old=90)
    _event(tmp_path, "vogel_jung", days_old=30)
    _event(tmp_path, "vogel_bestaetigt", days_old=90, confirmed=True)
    _event(tmp_path, "elster", days_old=90, bird_species="Elster", time="2026-08-01T08:00:00")
    _event(tmp_path, "bewegung", days_old=90, labels=("motion",))
    return tmp_path, runtime


def test_ohne_speichern_bleibt_die_bisherige_frist(archive, caplog):
    root, runtime = archive
    cleanup_old(EventStore(str(root)), 365)
    assert "vogel_alt" in _ids(root)
    assert UNNAMED_BIRD_KEY not in runtime
    # Names the row it is about: "Aufbewahrung von 365 auf 60 Tage" read as
    # if every clip were to go after 60 days.
    assert "Vögel ohne Art: Frist von 365 auf 60 Tage verkürzt" in caplog.text
    assert "Mediathek-Verwaltung" in caplog.text


def test_nach_dem_speichern_gehen_nur_die_alten_ohne_art(archive):
    root, runtime = archive
    acknowledge_payload("storage", {"retention_unnamed_bird_days": 60})
    assert runtime[UNNAMED_BIRD_KEY] == 60
    cleanup_old(EventStore(str(root)), 365)
    assert _ids(root) == {"vogel_jung", "vogel_bestaetigt", "elster", "bewegung"}


def test_die_vorschau_rechnet_mit_derselben_frist(archive):
    root, _ = archive
    store = EventStore(str(root))
    assert preview_cleanup(store, 365)["retire"]["events"] == 0
    tried = preview_cleanup(store, 365, unnamed_bird_days=60)
    assert tried["retire"]["events"] == 1
    assert tried["per_species"] == {"Vogel ohne Art": 1}
    acknowledge_payload("storage", {"retention_unnamed_bird_days": 60})
    assert preview_cleanup(store, 365)["unnamed_bird_days"] == 60
    assert _ids(root) == {"vogel_alt", "vogel_jung", "vogel_bestaetigt", "elster", "bewegung"}


def test_nie_laenger_als_die_hauptfrist(archive):
    root, _ = archive
    acknowledge_payload("storage", {"retention_unnamed_bird_days": 60})
    assert preview_cleanup(EventStore(str(root)), 20)["unnamed_bird_days"] == 20
