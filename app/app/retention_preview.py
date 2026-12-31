"""What the retention sweep WOULD retire — a dry run that moves nothing.

``cleanup_old`` answers "what goes?" only by doing it. That was fine
while the archive was a few weeks deep; it is not fine for a restored
backup of half a year, where the operator wants the numbers first:
„davor mach aber mal n auswertung … danach will ich dann die
aussortierung nach den neuen regeln fahren".

The preview runs the sweep's own plan (``storage_retention.expiry_plan``)
and only counts. ``keep`` and ``every_days`` may differ from the saved
settings, so two variants can be compared before either is saved.
"""

from __future__ import annotations

import json
from pathlib import Path

from .storage_retention import MIN_RETENTION_DAYS, expiry_plan, species_keep_settings


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _group_of(event_id: str, paths: list) -> str:
    """The event's species, else „Vogel ohne Art" for a bird the
    classifier could not name, else „ohne Art". The middle group is
    called out because no species rule protects it: „ich will auch
    videos von vögeln über jahre sammeln"."""
    for path in paths:
        if path.name == f"{event_id}.json":
            try:
                payload = json.loads(path.read_text(encoding="utf-8")) or {}
            except (OSError, ValueError):
                break
            species = str(payload.get("bird_species") or "").strip()
            if species:
                return species
            if "bird" in (payload.get("labels") or []):
                return "Vogel ohne Art"
            break
    return "ohne Art"


def _total(events_dir: Path) -> dict:
    files = [p for p in events_dir.rglob("*") if p.is_file()]
    return {"files": len(files), "bytes": sum(_size(p) for p in files)}


def _tally(buckets: dict) -> tuple:
    retire = {"events": 0, "files": 0, "bytes": 0}
    per_camera: dict = {}
    per_species: dict = {}
    for (cam_id, event_id), paths in buckets.items():
        size = sum(_size(p) for p in paths)
        for row in (retire, per_camera.setdefault(cam_id, {"events": 0, "files": 0, "bytes": 0})):
            row["events"] += 1
            row["files"] += len(paths)
            row["bytes"] += size
        group = _group_of(event_id, paths)
        per_species[group] = per_species.get(group, 0) + 1
    return retire, per_camera, per_species


def preview_cleanup(store, retention_days: int, keep=None, every_days=None) -> dict:
    """Summary of what ``cleanup_old(retention_days)`` would retire now.

    ``keep`` / ``every_days`` default to the saved settings. Raises
    ``ValueError`` for a window the sweep itself would refuse.
    """
    if retention_days < MIN_RETENTION_DAYS:
        raise ValueError(f"retention_days must be >= {MIN_RETENTION_DAYS}")
    saved_keep, saved_every = species_keep_settings()
    keep = saved_keep if keep is None else keep
    every_days = saved_every if every_days is None else every_days
    rules = {"retention_days": retention_days, "keep": keep, "every_days": every_days}
    if not store.events_dir.exists():
        return {**rules, "total": {"files": 0, "bytes": 0}, "retire": {"events": 0}}
    cutoff, protected, collected = expiry_plan(store, retention_days, None, keep, every_days)
    buckets, preserved_ids, preserved_files, tl_records = collected
    retire, per_camera, per_species = _tally(buckets)
    return {
        **rules,
        "cutoff": cutoff.strftime("%Y-%m-%d"),
        "total": _total(store.events_dir),
        "retire": retire,
        "per_camera": per_camera,
        "per_species": dict(sorted(per_species.items(), key=lambda kv: -kv[1])),
        "protected": {
            **protected,
            "expired_but_kept_events": len(preserved_ids),
            "expired_but_kept_files": preserved_files,
            "timelapse_records": tl_records,
        },
    }
