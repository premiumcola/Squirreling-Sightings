"""Which files under ``motion_detection/`` make up one event, and how old
the event is.

The retention sweep retires events, not files: a clip without its
manifest has lost species and label, and a manifest without its clip is
deleted for good by ``purge_orphans``.
"""

from __future__ import annotations

from pathlib import Path

from .scrub_sprite import SPRITE_DIR

_MEDIA_SUFFIXES = (".mp4", ".jpg")


def is_contact_sheet(path: Path) -> bool:
    """The scrub filmstrip ``scrub/<id>.jpg``. It is derived from the clip
    and shares its basename with the event's real snapshot."""
    return path.parent.name == SPRITE_DIR


def _camera_of(events_dir: Path, path: Path) -> str:
    """Camera id a file under ``motion_detection/`` belongs to, or
    ``_lose`` for the odd file lying directly in the tree root."""
    parts = path.relative_to(events_dir).parts
    return parts[0] if len(parts) > 1 else "_lose"


def files_by_event(events_dir: Path) -> dict:
    """Every file, grouped by ``(camera, event_id)``.

    Companions share the event id up to the first dot — `<id>.json`,
    `<id>.jpg`, `<id>.mp4`, `<id>.tracks.json`, `<id>.best.jpg`.
    """
    events: dict = {}
    for path in events_dir.rglob("*"):
        if path.is_file():
            key = (_camera_of(events_dir, path), path.name.split(".", 1)[0])
            events.setdefault(key, []).append(path)
    return events


def recorded_at(paths: list) -> float | None:
    """Timestamp an event's age is counted from: its newest clip or
    snapshot. Manifests, tracks, contact sheets and Telegram previews are
    rewritten long after the recording, so they only count when there is
    nothing else. ``None`` when no file can be read."""
    stamps: dict = {True: [], False: []}
    for path in paths:
        media = (
            path.suffix in _MEDIA_SUFFIXES
            and not is_contact_sheet(path)
            and not path.name.endswith(".best.jpg")
        )
        try:
            stamps[media].append(path.stat().st_mtime)
        except OSError:
            continue
    return max(stamps[True] or stamps[False], default=None)
