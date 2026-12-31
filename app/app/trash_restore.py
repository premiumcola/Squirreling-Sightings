"""Put the files of one trash entry back where ``meta.json`` says they
came from. Split from ``trash.py``, which is at its size ceiling."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from .camera_runtime._recording._thumbnail import extract_motion_thumbnail
from .event_files import is_contact_sheet

log = logging.getLogger(__name__)


def _overwritten_snapshots(rels: list) -> list:
    """Snapshots whose picture was lost in the trash.

    Until 2026-12-31 the sweep moved ``<day>/<id>.jpg`` and the contact
    sheet ``<day>/scrub/<id>.jpg`` into the same flat directory, one over
    the other. An entry that lists both holds a single picture.
    """
    listed = set(rels)
    snapshots = [Path(r).parent.parent / Path(r).name for r in rels if is_contact_sheet(Path(r))]
    return [s for s in snapshots if s.as_posix() in listed]


def _rebuild_snapshot(store_root: Path, rel: Path) -> None:
    """Take the snapshot from the clip again. Without a readable clip the
    picture that is there stays."""
    day_dir = store_root / rel.parent
    for name in (f"{rel.stem}.mp4", f"{rel.stem}.raw.mp4"):
        if (day_dir / name).exists():
            camera_id = rel.parts[1] if len(rel.parts) > 2 else ""
            extract_motion_thumbnail(camera_id, day_dir / name, day_dir, rel.stem, store_root, "")
            return


def restore_recorded_files(ev_dir: Path, store_root: Path, rels: list) -> int:
    """Put every file listed in ``meta['files']`` back at its recorded
    storage-relative path. Returns how many made it back."""
    overwritten = _overwritten_snapshots(rels)
    moved = 0
    for rel in rels:
        src = ev_dir / Path(rel).name
        if not src.exists():
            continue
        path = Path(rel)
        if is_contact_sheet(path) and path.parent.parent / path.name in overwritten:
            continue
        target = store_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(src), str(target))
            moved += 1
        except Exception as e:
            log.warning("[storage] Wiederherstellen von %s fehlgeschlagen: %s", rel, e)
    for snapshot in overwritten:
        _rebuild_snapshot(store_root, snapshot)
    return moved
