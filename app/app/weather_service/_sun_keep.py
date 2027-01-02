"""One sunrise and one sunset per week outlive the retention window.

Roman, 02.01.2027: „Ich will von den sonnenaufgang wie von vögeln zu
jeder jahreszeit drin haben also nicht nur 30 tage und dann weg". Same
idea and same calendar spans as the bird rule
(``species_board._one_per_period``), counted per camera and per phase.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from ..species_video_count import period_index
from ._sighting_files import sibling


def _video_bytes(manifest: Path) -> int:
    try:
        return sibling(manifest, ".mp4").stat().st_size
    except OSError:
        return 0


def sun_keepers(entries: Iterable[tuple[Path, dict, datetime]], every_days: int) -> set[Path]:
    """The manifests the sweep must spare: per camera, phase and span of
    ``every_days`` days the best video. ``0`` switches the rule off.

    Best is a pinned one, then a scheduled run over a test run, then the
    one with the most golden light (``_sun_light.py``), then the largest
    file. A video too small to be one never takes a slot, otherwise a
    failed encode would push out the good evening next to it.
    """
    # Here, not at the top: media_index pulls in camera_runtime, which needs
    # settings._consts — and that module loads this package halfway through.
    from ..media_index import MIN_VIDEO_BYTES

    best: dict[tuple, tuple] = {}
    for manifest, entry, started in entries:
        period = period_index(started.isoformat(), every_days)
        size = _video_bytes(manifest)
        if period is None or size < MIN_VIDEO_BYTES:
            continue
        phase = entry.get("sun_phase") or manifest.parent.name
        slot = (manifest.parent.parent.name, phase, period)
        # -1 for a video the decoder could not read: any readable one wins.
        rating = (entry.get("light") or {}).get("rating")
        golden = -1 if rating is None else rating
        rank = (bool(entry.get("pinned")), not entry.get("is_test"), golden, size, manifest.name)
        if slot not in best or rank > best[slot][0]:
            best[slot] = (rank, manifest)
    return {manifest for _, manifest in best.values()}
