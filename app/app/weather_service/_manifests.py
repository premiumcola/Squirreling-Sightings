from __future__ import annotations

# ruff: noqa: F401
# Comprehensive per-mixin import block — some symbols are unused in this
# mixin but kept identical across mixins so methods can move between them
# without import bookkeeping. See service.py for the canonical import list.
import json
import logging
import os
import shutil
import subprocess
import threading
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from ._consts import (
    SUN_SKIP_EVENT_TYPE,
    EVENT_ICON_HEX,
    EVENT_LABEL_DE,
    HISTORY_FIELD_TO_EVENT,
    HISTORY_FIELDS,
    HISTORY_LABELS_DE,
    HISTORY_MAXLEN,
    HISTORY_UNITS,
    _atomic_write_json,
    _is_quiet_now,
    _safe_dt,
    _safe_subset,
    log,
)
from ._sighting_files import repair_identity, sighting_files


class ManifestsMixin:
    """Sighting + recap CRUD endpoints + service status.

    Mixin for WeatherService. Methods access shared state via `self.*`
    (cfg, runtimes, settings_store, scheduler, etc.) which live on the
    concrete class.
    """

    def _sightings_dir(self) -> Path:
        # The settings_store doesn't have a clean "storage_root" accessor;
        # we read it the same way camera_runtime does — through the global
        # cfg block exposed by export_effective_config. Falls back to /app.
        try:
            return (
                Path(self.settings_store.base_config.get("storage", {}).get("root", "/app/storage"))
                / "weather"
            )
        except Exception:
            return Path("/app/storage/weather")

    def list_sightings(
        self,
        cam_id: str | None = None,
        event_type: str | None = None,
        since_iso: str | None = None,
        until_iso: str | None = None,
        page: int = 0,
        page_size: int = 50,
    ) -> dict:
        """Walk the sightings directory tree and return a paginated list +
        a counts-per-event-type aggregate for filter pills."""
        root = self._sightings_dir()
        items: list[dict] = []
        counts: dict[str, int] = {k: 0 for k in EVENT_LABEL_DE}
        if not root.exists():
            return {"items": [], "counts": counts, "total": 0, "page": page, "page_size": page_size}
        since_dt = _safe_dt(since_iso) if since_iso else None
        until_dt = _safe_dt(until_iso) if until_iso else None
        for cam_dir in root.iterdir():
            if not cam_dir.is_dir():
                continue
            if cam_id and cam_dir.name != cam_id:
                continue
            for evt_dir in cam_dir.iterdir():
                if not evt_dir.is_dir():
                    continue
                # Skip recap dir + scratch dirs leaked from a crashed encode.
                if evt_dir.name == "recaps" or evt_dir.name.startswith(".scratch_"):
                    continue
                # Pre-filter by directory name when the requested event_type
                # has a 1:1 dir mapping. Sun-Timelapse subtypes share one
                # dir ("sun_timelapse") and event_timelapse triggers share
                # the "event_timelapse" dir, so we always recurse those and
                # filter post-translation.
                _is_sun_request = event_type in (
                    "sun_timelapse_rise",
                    "sun_timelapse_set",
                    "sun_timelapse",
                    # The failed runs live in the same two directories as
                    # the successful ones — they ARE those runs.
                    SUN_SKIP_EVENT_TYPE,
                )
                _is_evt_tl_request = event_type in (
                    "thunder_rising",
                    "front_passing",
                    "storm_front",
                    "event_timelapse",
                )
                if (
                    event_type
                    and not _is_sun_request
                    and not _is_evt_tl_request
                    and evt_dir.name != event_type
                ):
                    continue
                for jf in evt_dir.glob("*.json"):
                    try:
                        m = json.loads(jf.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    # No id, no sighting: the quality sidecars
                    # (`<name>.mp4.qa.json`) match the same glob.
                    if not isinstance(m, dict) or not m.get("id"):
                        continue
                    started = _safe_dt(m.get("started_at", "")) or datetime.min
                    if since_dt and started < since_dt:
                        continue
                    if until_dt and started > until_dt:
                        continue
                    et = m.get("event_type") or evt_dir.name
                    # AUSGEFALLEN. A sun run that never produced a video
                    # leaves a `<stem>_skip.json` saying why (see
                    # `_sun_tl._write_sun_skip_json`). It is a real record
                    # of a real night, so it belongs in this list — but it
                    # is NOT footage, and it used to be bucketed under the
                    # directory name („sunrise_timelapse"), a key no
                    # label map knows. Named here, counted here, and
                    # filtered out of the media feed by
                    # `weather_episodes._footage_sources`.
                    if et == SUN_SKIP_EVENT_TYPE:
                        if event_type and event_type != et:
                            continue
                        counts[et] = counts.get(et, 0) + 1
                        items.append(m)
                        continue
                    # Sun-Timelapse: collapse the generic "sun_timelapse"
                    # event_type onto the phase-specific display type so the
                    # frontend's WEATHER_TYPES map (sun_timelapse_rise /
                    # sun_timelapse_set) drives both pills and card badges
                    # without any special-casing on the JS side.
                    if et == "sun_timelapse":
                        sp = (m.get("sun_phase") or "").lower()
                        if sp == "sunrise":
                            et = "sun_timelapse_rise"
                        elif sp == "sunset":
                            et = "sun_timelapse_set"
                        m["event_type"] = et
                    elif et == "event_timelapse":
                        # Trigger field carries the WEATHER_TYPES key
                        # (thunder_rising / front_passing / storm_front);
                        # surface that as the display type.
                        trig = (m.get("trigger") or "").lower()
                        if trig in ("thunder_rising", "front_passing", "storm_front"):
                            et = trig
                        m["event_type"] = et
                    if (
                        event_type
                        and et != event_type
                        and not (event_type == "sun_timelapse" and et.startswith("sun_timelapse"))
                        and not (
                            event_type == "event_timelapse"
                            and et in ("thunder_rising", "front_passing", "storm_front")
                        )
                    ):
                        continue
                    counts[et] = counts.get(et, 0) + 1
                    if self._manifest_path_for(m["id"]) != jf:
                        m["event_type"] = et
                        repair_identity(m, jf)
                    items.append(m)
        items.sort(key=lambda m: m.get("started_at", ""), reverse=True)
        total = len(items)
        start = max(0, page) * page_size
        end = start + page_size
        return {
            "items": items[start:end],
            "counts": counts,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_sighting(self, sighting_id: str) -> dict | None:
        path = self._manifest_path_for(sighting_id)
        if not path or not path.exists():
            return None
        try:
            m = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        # Mirror list_sightings: collapse the on-disk generic type onto the
        # phase-specific display value the frontend WEATHER_TYPES map uses.
        et = m.get("event_type")
        if et == "sun_timelapse":
            sp = (m.get("sun_phase") or "").lower()
            if sp == "sunrise":
                m["event_type"] = "sun_timelapse_rise"
            elif sp == "sunset":
                m["event_type"] = "sun_timelapse_set"
        elif et == "event_timelapse":
            trig = (m.get("trigger") or "").lower()
            if trig in ("thunder_rising", "front_passing", "storm_front"):
                m["event_type"] = trig
        return m

    def delete_sighting(self, sighting_id: str) -> bool:
        """Best-effort delete: scrub every sibling file that shares the
        sighting's stem regardless of which (if any) of them exist.

        Used to bail out with `False` when the manifest JSON was
        missing — the canonical "ghost" case where the user sees a
        listed entry (because the cache or the on-disk frames remain)
        but the JSON sidecar was already gone, leaving the entry
        permanently undeletable from the UI. We now treat a missing
        manifest as a half-deleted record and continue scrubbing the
        remaining siblings so the entry disappears on next reload.

        Only returns `False` when the sighting_id can't be parsed at
        all (route handler returns 404 in that case). Missing files
        are not errors — silently skipped.
        """
        path = self._manifest_path_for(sighting_id)
        if path is None:
            return False
        if not self._delete_sighting_files(path):
            log.info("[weather] delete %s: nothing on disk — treated as already-gone", sighting_id)
        return True

    def _delete_sighting_files(self, manifest: Path) -> bool:
        """Move every file of the sighting at ``manifest`` to the trash.
        Returns whether anything was there.

        Weather deletes used to be HARD while motion deletes went to the
        Papierkorb — a split that only worked while the two archives were
        two screens. They are becoming one library with one Papierkorb
        button, and a button that restores half the grid and silently
        destroys the other half is worse than no button. So: same trash,
        same grace period, same restore path.
        """
        name = manifest.name[: -len(".json")]
        present = sighting_files(manifest)
        any_removed = False
        if present:
            try:
                from ..trash import retire_to_trash

                cam_id = manifest.parent.parent.name or "weather"
                moved = retire_to_trash(self._sightings_dir().parent, cam_id, name, present)
                any_removed = moved > 0
            except Exception as e:
                log.warning("[weather] delete %s: Papierkorb nicht erreichbar: %s", name, e)
            # Anything the trash could not file away is still removed —
            # `retire_to_trash` leaves such a file in place on purpose, and
            # a delete that silently leaves the clip in the grid would read
            # as broken.
            for p in present:
                try:
                    if p.exists():
                        p.unlink()
                        any_removed = True
                except FileNotFoundError:
                    pass
                except Exception as e:
                    log.warning("[weather] delete %s: %s", p.name, e)
        # Also scrub any leftover scratch frame dir from a crashed
        # capture — `.scratch_<stem>/` next to the manifest. Best-
        # effort only; never blocks the delete result.
        try:
            scratch = manifest.parent / f".scratch_{name}"
            if scratch.exists() and scratch.is_dir():
                import shutil as _sh

                _sh.rmtree(scratch, ignore_errors=True)
                any_removed = True
        except Exception as e:
            log.debug("[weather] delete scratch %s: %s", name, e)
        return any_removed

    def set_sighting_pinned(self, sighting_id: str, pinned: bool) -> bool:
        """Toggle the "keep forever" flag on one sighting's manifest.

        ``pinned: true`` means the nightly weather retention sweep
        (weather_service/_retention.py) skips this sighting regardless
        of age — the pin icon on the card. Read-modify-write on the
        single manifest JSON; sidecar files (mp4/jpg) are untouched.
        Returns False when the manifest can't be found or parsed.
        """
        path = self._manifest_path_for(sighting_id)
        if not path or not path.exists():
            return False
        try:
            m = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            log.warning("[weather] pin toggle: unreadable manifest %s: %s", sighting_id, e)
            return False
        m["pinned"] = bool(pinned)
        _atomic_write_json(path, m)
        log.info("[weather] %s: %s", sighting_id, "angepinnt" if pinned else "Pin entfernt")
        return True

    def _manifest_path_for(self, sighting_id: str) -> Path | None:
        # ID shape: <cam_id>__<event>__<ts_label>
        try:
            cam_id, evt, ts = sighting_id.split("__", 2)
        except ValueError:
            return None
        # Sun-Timelapse: per-phase dirs (sunrise_timelapse/sunset_timelapse)
        # are the new on-disk layout; the legacy shared "sun_timelapse/"
        # is still accepted as a fallback so manifests written before the
        # boot migration ran (or recovered from backup) keep resolving.
        sun_rise_aliases = ("sun_timelapse_rise", "sun_timelapse_sunrise")
        sun_set_aliases = ("sun_timelapse_set", "sun_timelapse_sunset")
        sun_dir_lookup = None
        if evt in sun_rise_aliases:
            sun_dir_lookup = ("sunrise_timelapse", "sun_timelapse")
        elif evt in sun_set_aliases:
            sun_dir_lookup = ("sunset_timelapse", "sun_timelapse")
        elif evt == "sun_timelapse":
            sun_dir_lookup = ("sunrise_timelapse", "sunset_timelapse", "sun_timelapse")
        if sun_dir_lookup:
            cam_root = self._sightings_dir() / cam_id
            for d in sun_dir_lookup:
                p = cam_root / d / f"{ts}.json"
                if p.exists():
                    return p
            # Nothing exists — return the canonical (new) path so callers
            # that only rely on .exists() get a clean False.
            return cam_root / sun_dir_lookup[0] / f"{ts}.json"
        # Event-Timelapse: id encodes the trigger kind (thunder_rising /
        # front_passing / storm_front) but all live in event_timelapse/.
        if evt in ("thunder_rising", "front_passing", "storm_front"):
            evt = "event_timelapse"
        return self._sightings_dir() / cam_id / evt / f"{ts}.json"

    def status(self) -> dict:
        with self._lock:
            out = dict(self._status)
        # WHY THERE IS NO VIDEO. A sun run that fails leaves a skip record
        # naming the reason (`_sun_tl._write_sun_skip_json`), and until now
        # nothing read it — so a missing sunrise looked exactly like a
        # sunrise that was never scheduled: „Es sind keine sunrise sunset
        # timelapses da." The last handful ride along with the status the
        # weather panel already polls, so the answer is one request away
        # instead of buried in a log ring buffer that rolls over in half
        # an hour.
        out["sun_skips"] = self.recent_sun_skips()
        return out

    def recent_sun_skips(self, limit: int = 10) -> list[dict]:
        """The most recent sun-timelapse runs that produced no video.

        Newest first, trimmed to the fields that answer the question:
        which camera, which phase, when, why, and how close it got.
        Best-effort — a diagnostic must never be the reason a status call
        fails.
        """
        try:
            res = self.list_sightings(event_type=SUN_SKIP_EVENT_TYPE, page=0, page_size=limit)
        except Exception:
            log.debug("[weather] Ausfallliste nicht lesbar", exc_info=True)
            return []
        out = []
        for m in res.get("items") or []:
            out.append(
                {
                    "id": m.get("id"),
                    "cam_id": m.get("cam_id") or m.get("camera_id"),
                    "phase": m.get("sun_phase") or m.get("phase"),
                    "at": m.get("started_at") or m.get("captured_at"),
                    "reason": m.get("skip_reason"),
                    "frames": m.get("n_written"),
                    "frames_required": m.get("min_required"),
                }
            )
        return out

    # ── History (Wetterstatistik) ──────────────────────────────────────────
    def list_recaps(self) -> list[dict]:
        root = self._recaps_dir()
        if not root.exists():
            return []
        items: list[dict] = []
        for jf in root.glob("*.json"):
            try:
                items.append(json.loads(jf.read_text(encoding="utf-8")))
            except Exception:
                continue
        items.sort(key=lambda m: m.get("period_end", m.get("built_at", "")), reverse=True)
        return items

    def get_recap(self, recap_id: str) -> dict | None:
        path = self._recaps_dir() / f"{recap_id}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    # ── Sonnen-Timelapse (Phase: Sun-TL) ────────────────────────────────────
