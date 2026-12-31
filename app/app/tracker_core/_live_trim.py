"""Bound a LIVE track's sample history.

The post-clip worker's tracks live one clip and are serialised whole
into tracks.json. A live track lives as long as its subject stays in
view, which for something that never leaves is the whole camera
session — see ``_consts.LIVE_SAMPLE_CAP`` for what that cost. Only
``LiveTracker.step_matches`` calls this; the post-clip path never does.
"""

from __future__ import annotations

from ._consts import LIVE_OBSERVED_TAIL, LIVE_SAMPLE_CAP
from ._motion import OBSERVED_SOURCES


def _observed(sample: dict) -> bool:
    return sample.get("source") in OBSERVED_SOURCES


def trim_live_samples(tracks) -> None:
    """Cut the middle out of every over-long sample list in ``tracks``.

    Fires once a list passes twice ``LIVE_SAMPLE_CAP`` and keeps the
    birth sample plus a tail of ``LIVE_SAMPLE_CAP`` samples, widened
    until it holds ``LIVE_OBSERVED_TAIL`` observed ones, so no reader
    sees a different tail than it would have. Cutting in batches keeps
    the cost at a few dict reads per appended sample. Dropped observed
    samples are counted on ``dropped_observed`` so
    ``_merge.track_quality_score`` keeps ranking on the whole history.
    """
    for tr in tracks:
        samples = tr.samples
        if len(samples) <= 2 * LIVE_SAMPLE_CAP:
            continue
        start = len(samples) - LIVE_SAMPLE_CAP
        kept = sum(1 for s in samples[start:] if _observed(s))
        while kept < LIVE_OBSERVED_TAIL and start > 1:
            start -= 1
            kept += _observed(samples[start])
        tr.dropped_observed += sum(1 for s in samples[1:start] if _observed(s))
        del samples[1:start]
