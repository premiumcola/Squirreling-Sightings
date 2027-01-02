"""Removes videos that cannot contain a picture.

What counts as useless is deliberately narrow, because this runs
unattended and deletes for good:

* an ``.mp4`` below ``MIN_VIDEO_BYTES``. The container header alone takes
  that much, so no frame fits in; most of these are 0 bytes.
* an ``.mp4.part``, the unfinished file of an encode that never ended,
  for example because the container was restarted in the middle.

Both only once they are a day old, so nothing that is still being written
is touched, and only when no entry claims the file: an entry carries the
time and the readings of a sighting and stays, with the integrity report
pointing at its video. ``.raw.mp4`` is never touched — it can be the only
copy of a recording.

The larger, damaged files the integrity report may list stay as well:
they can hold recoverable pictures, and deciding that is not a job for a
nightly sweep.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path, PurePosixPath

from .media_encode import PART_SUFFIX
from .media_index import MIN_VIDEO_BYTES, CameraIndex, camera_dirs_on_disk, scan_camera

log = logging.getLogger(__name__)

#: Every tree that holds videos — ``timelapse_frames`` has only stills.
VIDEO_TREES = ("motion_detection", "timelapse", "weather", "adhoc_clips")
MIN_AGE_S = 24 * 3600


def _is_useless(name: str, size: int) -> bool:
    if name.endswith(".mp4" + PART_SUFFIX):
        return True
    return name.endswith(".mp4") and not name.endswith(".raw.mp4") and size < MIN_VIDEO_BYTES


def _has_entry(rel: str, index: CameraIndex) -> bool:
    """True when a manifest next to the file, or the archive entry of a
    timelapse (``tl_<name>.json`` in the other tree), belongs to it."""
    base = rel.removesuffix(".mp4")
    return f"{base}.json" in index.sizes or f"tl_{PurePosixPath(base).name}" in index.tl_manifests


def sweep_broken_videos(storage_root: Path, now: float | None = None) -> int:
    """Delete the useless videos of every camera, return how many."""
    root = Path(storage_root)
    cutoff = (time.time() if now is None else now) - MIN_AGE_S
    removed: dict[str, int] = {}
    kept = 0
    for cam_id in sorted(camera_dirs_on_disk(root)):
        index = scan_camera(root, cam_id, trees=VIDEO_TREES)
        for rel in index.sizes:
            path = root / rel
            try:
                # Measured again right before the delete, not taken from
                # the walk: the file may have been finished since.
                stat = path.stat()
                if stat.st_mtime > cutoff or not _is_useless(path.name, stat.st_size):
                    continue
                if path.name.endswith(".mp4") and _has_entry(rel, index):
                    kept += 1
                    continue
                path.unlink()
            except OSError as e:
                log.warning("[storage] unbrauchbares Video %s nicht entfernt: %s", rel, e)
                continue
            removed[cam_id] = removed.get(cam_id, 0) + 1
    total = sum(removed.values())
    if total:
        log.info(
            "[storage] %d unbrauchbare Videos entfernt (%s)",
            total,
            ", ".join(f"{cam}: {n}" for cam, n in removed.items()),
        )
    if kept:
        log.info("[storage] %d leere Videos mit Eintrag behalten — siehe Integrität prüfen", kept)
    return total
