"""Where an event JSON lives under ``motion_detection/<cam>/``.

Kept apart from :mod:`app.storage` so the store stays under its size
budget; ``event_date_subdir`` is re-exported there because that is where
every caller already imports it from.
"""

from __future__ import annotations

from pathlib import Path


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


def _is_plain_name(name: str) -> bool:
    """One path component with no way up — what every real id is."""
    return "/" not in name and "\\" not in name and name != ".."


def find_event_json(cam_dir: Path, event_id: str) -> Path | None:
    """The ``<event_id>.json`` under one camera tree, or None.

    ``add_event`` writes to exactly two places — the camera root for
    legacy/custom ids, the id's date folder otherwise — so those are
    probed first, root before date folder as the old walk found them.
    That is two stat calls where every lookup used to walk the camera's
    whole tree (every clip, thumb, sidecar and sprite), several times per
    recorded event. Only a miss still walks, which keeps events that sit
    anywhere else (merged, moved, older layouts) reachable.
    """
    name = f"{event_id}.json"
    if _is_plain_name(event_id):
        subdir = event_date_subdir(event_id)
        candidates = [cam_dir / name]
        if subdir is not None:
            candidates.append(cam_dir / subdir / name)
        for path in candidates:
            if path.is_file():
                return path
    return next(cam_dir.rglob(name), None)
