"""Where an event JSON lives under ``motion_detection/<cam>/``.

Kept apart from :mod:`app.storage` so the store stays under its size
budget; ``event_date_subdir`` is re-exported there because that is where
every caller already imports it from.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

# A date folder is exactly `YYYY-MM-DD`.
_DATE_LEN = 10

# How far a date folder may sit outside a [start, end] window and still be
# read. An event's folder and its `time` come from the same timestamp, so
# they agree; the slack only covers writers that dated one of the two
# differently around midnight (rescans, merges, recovered clips).
_PRUNE_SLACK = timedelta(days=1)


def event_date_subdir(event_id: str) -> str | None:
    """Derive the ``YYYY-MM-DD`` date-folder name from an event_id whose
    first 8 chars are ``YYYYMMDD`` (the standard
    ``%Y%m%d-%H%M%S-%f`` id format).

    Returns ``None`` for custom / legacy ids that don't start with 8
    digits, so callers fall back to the camera-root location and nothing
    breaks. This is the same date folder the mp4/jpg already use, so the
    event JSON ends up co-located with its media instead of littering
    the camera root."""
    head = event_id[:8]
    if len(head) == 8 and head.isdigit():
        return f"{head[:4]}-{head[4:6]}-{head[6:8]}"
    return None


def is_date_dir(name: str) -> bool:
    return len(name) == _DATE_LEN and name[4] == "-" and name[7] == "-" and name[:4].isdigit()


def _day_bound(iso: str | None, shift: timedelta) -> str | None:
    """``YYYY-MM-DD`` of an ISO timestamp moved by ``shift``, or None.

    None also when the shift leaves the calendar (``0001-01-01`` minus a
    day, ``9999-12-31`` plus one) — such a bound prunes nothing anyway."""
    try:
        day = datetime.strptime((iso or "")[:_DATE_LEN], "%Y-%m-%d") + shift
    except (ValueError, OverflowError):
        return None
    return day.strftime("%Y-%m-%d")


def event_json_files(cam_dir: Path, start: str | None = None, end: str | None = None):
    """Every ``*.json`` under the camera tree — what ``rglob("*.json")``
    yields — minus date folders lying wholly outside ``[start, end]``.

    Without a bound this is the full walk. With one, a dashboard asking
    for the last week of a year-old archive opens nine day folders, not
    three hundred and sixty-five; the exact ``time`` filter still runs
    on whatever is read. The camera root and any non-date folder are
    always walked, as before.
    """
    lo = _day_bound(start, -_PRUNE_SLACK)
    hi = _day_bound(end, _PRUNE_SLACK)
    for dirpath, dirnames, filenames in os.walk(cam_dir):
        if lo or hi:
            dirnames[:] = [
                n
                for n in dirnames
                if not is_date_dir(n) or not ((lo and n < lo) or (hi and n > hi))
            ]
        base = Path(dirpath)
        for name in filenames:
            if name.endswith(".json"):
                yield base / name


def is_plain_id(name: str) -> bool:
    """One literal path component — what every real camera and event id
    is. Rejects ``.``/``..``, separators and glob characters: a camera id
    of ``..`` from a URL put the lookup in the storage root, where event
    ``settings`` was ``settings.json``; an event id of ``*`` made the
    fallback walk match any event."""
    return (
        name not in ("", ".", "..")
        and "/" not in name
        and "\\" not in name
        and not any(c in name for c in "*?[")
    )


def find_event_json(cam_dir: Path, event_id: str) -> Path | None:
    """The ``<event_id>.json`` under one camera tree, or None.

    ``add_event`` writes to exactly two places — the camera root for
    legacy/custom ids, the id's date folder otherwise — so those are
    probed first, root before date folder as the old walk found them.
    That is two stat calls where every lookup used to walk the camera's
    whole tree (every clip, thumb, sidecar and sprite), several times per
    recorded event. Only a miss still walks, which keeps events that sit
    anywhere else (merged, moved, older layouts) reachable. An id that is
    not a plain name finds nothing (see ``is_plain_id``).
    """
    if not is_plain_id(event_id):
        return None
    name = f"{event_id}.json"
    subdir = event_date_subdir(event_id)
    candidates = [cam_dir / name]
    if subdir is not None:
        candidates.append(cam_dir / subdir / name)
    for path in candidates:
        if path.is_file():
            return path
    return next(cam_dir.rglob(name), None)
