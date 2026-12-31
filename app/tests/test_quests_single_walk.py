"""Quest evaluation walks each camera's event archive once per pass.

Traced cost: `evaluate_quests` called `store.list_events` per QUEST,
not per pass, although `_all_motion_events_in_window` claimed the
opposite. `EventStore.list_events` parses every event JSON of a camera
whatever the window, and a full re-evaluation runs after every
finished motion event (`_publish_quests`). In December six quests are
active: six full archive walks per camera per event.

The progress numbers below are pinned against the per-quest walk, so
the single walk must reproduce them exactly.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from app.quests import evaluate_quests
from app.storage import EventStore

_EVENTS = {
    "cam_a": [
        ("20261201-080000", ["squirrel"], None),
        ("20261215-183000", ["squirrel"], None),
        ("20261219-063000", ["squirrel"], None),
        ("20261130-181000", ["squirrel"], None),  # before every December window
        ("20261202-090000", ["bird"], "Kohlmeise"),
        ("20261214-100000", ["bird"], "Blaumeise"),
        ("20261214-110000", ["bird"], "kohlmeise"),  # same species, other case
        ("20261220-130000", ["squirrel"], None),  # after "now"
    ],
    "cam_b": [
        ("20261218-070000", ["squirrel"], None),
        ("20261210-184500", ["bird"], "Rotkehlchen"),
        ("20261115-120000", ["bird"], "Elster"),
        ("20261128-090000", ["squirrel"], None),  # only in an early-December week
    ],
}


def _iso(stamp: str) -> str:
    d, t = stamp.split("-")
    return f"{d[:4]}-{d[4:6]}-{d[6:]}T{t[:2]}:{t[2:4]}:{t[4:]}"


@pytest.fixture
def store(tmp_storage_root):
    s = EventStore(str(tmp_storage_root))
    for cam_id, rows in _EVENTS.items():
        for i, (stamp, labels, species) in enumerate(rows):
            ev = {"event_id": f"{stamp}-{i:06d}", "time": _iso(stamp), "labels": labels}
            if species:
                ev["bird_species"] = species
            s.add_event(cam_id, ev)
    return s


def _progress(store, tmp_storage_root, now: datetime) -> dict:
    data, _ = evaluate_quests(store, {}, list(_EVENTS), tmp_storage_root, now=now)
    suffix = f"_{now.year}"
    return {qid[: -len(suffix)]: q["progress"] for qid, q in data["quests"].items()}


def test_progress_matches_the_per_quest_walk(store, tmp_storage_root):
    assert _progress(store, tmp_storage_root, datetime(2026, 12, 20, 12, 0)) == {
        "wintervorrat": 4,
        "fruehlingschor": 0,
        "vogelvielfalt": 3,
        "eichhoernchen_wache": 3,
        "goldene_stunde": 2,
        "stammgast": 7,
        "morgenrunde": 2,
    }


def test_a_rolling_week_reaching_into_last_month(store, tmp_storage_root):
    # Week = 26 Nov – 3 Dec; the month and December windows start 1 Dec.
    assert _progress(store, tmp_storage_root, datetime(2026, 12, 3, 12, 0)) == {
        "wintervorrat": 1,
        "fruehlingschor": 0,
        "vogelvielfalt": 1,
        "eichhoernchen_wache": 3,
        "goldene_stunde": 0,
        "stammgast": 2,
        "morgenrunde": 0,
    }


def test_one_archive_walk_per_camera(store, tmp_storage_root, monkeypatch):
    walks: list = []
    real = store.list_events

    def _counting(cam_id, **kw):
        walks.append(cam_id)
        return real(cam_id, **kw)

    monkeypatch.setattr(store, "list_events", _counting)
    evaluate_quests(store, {}, list(_EVENTS), tmp_storage_root, now=datetime(2026, 12, 20, 12))

    assert sorted(walks) == sorted(_EVENTS)
