"""Remove what no longer describes anything under ``motion_detection/``.

Runs after every media scan, so on every start. An event is an orphan only
when NONE of its files is left: deleting the manifest because one of two
is gone took species and label with it, and the next scan registered the
surviving picture as a nameless motion event.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .camera_runtime._recording._stages import STAGE_FAILED, STAGE_READY
from .camera_runtime._recording._thumbnail import extract_motion_thumbnail
from .storage import _atomic_write_text
from .storage_retention import TIMELAPSE_ID_PREFIX

log = logging.getLogger(__name__)

#: A clip in any other stage still belongs to the recorder. Events from
#: before the stages existed carry none.
_SETTLED = (None, "", STAGE_READY, STAGE_FAILED)


def _unvouched(sidecar: Path, event_id: str, kept: set[str]) -> bool:
    """No event manifest stands behind ``sidecar`` any more.

    ``kept`` is what the first pass saw; an event recorded while that pass
    ran is missing from it. Its manifest sits next to the clip, as the
    sidecar does, so one stat keeps it from losing its fresh tracks.json
    or best.jpg."""
    name = f"{event_id}.json"
    return name not in kept and not sidecar.with_name(name).exists()


def _mend(root: Path, manifest: Path, event: dict, video: Path | None) -> None:
    """One of the event's two files is gone: take the snapshot from the
    clip again, or let the event go on as a picture."""
    if video is None:
        event["video_lost_relpath"] = event["video_relpath"]
        event["video_relpath"] = event["video_url"] = None
        log.warning("[storage] %s: Video fehlt, Ereignis bleibt mit Bild", manifest.stem)
    else:
        rel, url = extract_motion_thumbnail(
            str(event.get("camera_id") or ""), video, video.parent, manifest.stem, root, ""
        )
        log.info("[storage] %s: Vorschaubild fehlte, neu aus dem Video: %s", manifest.stem, rel)
        if rel is None or rel == event["snapshot_relpath"]:
            return
        event.update(snapshot_relpath=rel, snapshot_url=url, thumb_url=url)
    _atomic_write_text(manifest, json.dumps(event, ensure_ascii=False, indent=2))


def _keep_manifest(root: Path, manifest: Path) -> bool:
    """Whether the event still has something to show. Mends it if only
    one of its two files is left."""
    try:
        event = json.loads(manifest.read_text(encoding="utf-8"))
        snap_rel, vid_rel = event.get("snapshot_relpath"), event.get("video_relpath")
    except Exception as e:
        # An unparseable manifest names no media, so it counts as an
        # orphan. Logged so the deletion is visible.
        log.warning("[storage] removing malformed event JSON %s: %s", manifest, e)
        return False
    if event.get("stage") not in _SETTLED:
        return True
    snap_gone = bool(snap_rel) and not (root / snap_rel).exists()
    video_gone = bool(vid_rel) and not (root / vid_rel).exists()
    if not snap_gone and not video_gone:
        return True
    if video_gone and (snap_gone or not snap_rel):
        return False
    if snap_gone and not vid_rel:
        return False
    if video_gone and manifest.name.startswith(TIMELAPSE_ID_PREFIX):
        # Registered from the mp4 on every start; it holds nothing else.
        return False
    try:
        _mend(root, manifest, event, None if video_gone else root / vid_rel)
    except Exception as e:
        log.warning("[storage] %s nicht repariert, bleibt unverändert: %s", manifest.name, e)
    return True


def purge_orphans(store) -> int:
    """Delete manifests without any file left, then the sidecars no
    manifest stands behind. Returns the count removed."""
    removed = 0
    if not store.events_dir.exists():
        return 0
    for cam_dir in (d for d in store.events_dir.iterdir() if d.is_dir()):
        # Names of the manifests still standing. The sidecar passes look
        # their event up here instead of walking the tree per sidecar.
        kept: set[str] = set()
        for jf in list(cam_dir.rglob("*.json")):
            if jf.name.endswith(".tracks.json"):
                continue
            if _keep_manifest(store.root, jf):
                kept.add(jf.name)
            else:
                jf.unlink(missing_ok=True)
                removed += 1
        # `<id>.tracks.json` and the Telegram-only `<id>.best.jpg`.
        for suffix in (".tracks.json", ".best.jpg"):
            for sidecar in list(cam_dir.rglob(f"*{suffix}")):
                if _unvouched(sidecar, sidecar.name.removesuffix(suffix), kept):
                    sidecar.unlink(missing_ok=True)
                    removed += 1
    return removed
