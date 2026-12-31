"""A bounded ``list_events`` only opens the day folders it can match.

The timeline, stats_range and every Telegram "today" count ask for a
window; the store used to read and parse every event JSON the camera
ever kept before applying it. ``event_json_files`` now skips
``YYYY-MM-DD`` folders lying wholly outside the window (with a day of
slack), while the camera root and any non-date folder are read as before.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.storage import EventStore

CAM = "cam1"
DAY0 = datetime(2026, 8, 1, 12, 0, 0)


@pytest.fixture
def store(tmp_path: Path) -> EventStore:
    st = EventStore(str(tmp_path))
    for d in range(30):
        ts = DAY0 + timedelta(days=d)
        st.add_event(
            CAM,
            {
                "event_id": ts.strftime("%Y%m%d-%H%M%S-%f"),
                "time": ts.isoformat(timespec="seconds"),
                "snapshot_relpath": "x.jpg",
            },
        )
    return st


def _opened(monkeypatch) -> list:
    seen = []
    real = Path.read_text

    def spy(self, *a, **kw):
        seen.append(self)
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, "read_text", spy)
    return seen


def _unpruned(store: EventStore, start=None, end=None) -> list:
    """The old answer: parse everything, then filter on `time`."""
    out = []
    for f in store.camera_dir(CAM).rglob("*.json"):
        obj = json.loads(f.read_text(encoding="utf-8"))
        t = obj.get("time", "")
        if (start and t < start) or (end and t > end):
            continue
        out.append(obj)
    return sorted(out, key=lambda x: x["time"], reverse=True)


def test_out_of_window_day_folders_are_never_opened(store, monkeypatch):
    start, end = "2026-08-20T00:00:00", "2026-08-22T23:59:59"
    expected = _unpruned(store, start, end)
    seen = _opened(monkeypatch)
    got = store.list_events(CAM, start=start, end=end, limit=1000)
    assert got == expected
    assert [e["time"][:10] for e in got] == ["2026-08-22", "2026-08-21", "2026-08-20"]
    # three days in the window plus one of slack either side
    assert sorted({p.parent.name for p in seen}) == [
        "2026-08-19",
        "2026-08-20",
        "2026-08-21",
        "2026-08-22",
        "2026-08-23",
    ]


def test_open_ended_bounds_prune_one_side(store, monkeypatch):
    expected = _unpruned(store, start="2026-08-29T00:00:00")
    seen = _opened(monkeypatch)
    assert store.list_events(CAM, start="2026-08-29T00:00:00", limit=1000) == expected
    assert {p.parent.name for p in seen} == {"2026-08-28", "2026-08-29", "2026-08-30"}


def test_unbounded_and_unparsable_bounds_read_everything(store):
    assert store.count_events(CAM) == 30
    # a bound that is not an ISO date must not prune anything away
    assert store.list_events(CAM, start="z", limit=1000) == _unpruned(store, start="z")
    assert store.list_events(CAM, end="garbage", limit=1000) == _unpruned(store, end="garbage")


def test_root_and_non_date_folders_are_still_read(store):
    cam = store.camera_dir(CAM)
    (cam / "tl_daily.json").write_text(
        json.dumps({"event_id": "tl_daily", "time": "2026-08-21T06:00:00"})
    )
    odd = cam / "imported"
    odd.mkdir()
    (odd / "x.json").write_text(json.dumps({"event_id": "x", "time": "2026-08-21T07:00:00"}))
    got = store.list_events(CAM, start="2026-08-21T00:00:00", end="2026-08-21T23:59:59")
    assert {e["event_id"] for e in got} >= {"tl_daily", "x"}


def test_a_folder_a_day_off_its_time_is_still_found(store):
    # a writer that dated the folder before midnight and the event after
    late = store.camera_dir(CAM) / "2026-09-10"
    late.mkdir()
    (late / "late.json").write_text(json.dumps({"event_id": "late", "time": "2026-09-11T00:00:01"}))
    got = store.list_events(CAM, start="2026-09-11T00:00:00")
    assert [e["event_id"] for e in got] == ["late"]


def test_calendar_edge_bounds_do_not_raise(store):
    # the slack day would leave datetime's range; the bound then prunes nothing
    start, end = "0001-01-01T00:00:00", "9999-12-31T23:59:59"
    expected = _unpruned(store, start, end)
    assert store.list_events(CAM, start=start, end=end, limit=1000) == expected
    assert store.count_events(CAM, start=start, end=end) == 30
