"""A live track's sample list used to grow for as long as its subject stayed.

The live runtime keeps one ``Track`` per subject for the whole time the
detector keeps seeing it, and every tick appended a sample. A subject that
never leaves — a parked car, a cat asleep on the terrace — therefore grew
one list without bound: ~600 B a tick, ~350 MB a day at the default
150 ms frame interval. ``LiveTracker.step_matches`` now trims the middle
out of every over-long list (``_live_trim.py``), keeping the birth sample
and the tail every live reader looks at.

The post-clip worker must stay unbounded: tracks.json is the clip's whole
history, so its ``associate_detections`` calls never trim.
"""

from __future__ import annotations

import itertools
import random
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.tracker_core as tracker_core  # noqa: E402
from app.tracker_core import LiveTracker, TrackerState, associate_detections  # noqa: E402
from app.tracker_core import _live_trim  # noqa: E402
from app.tracker_core._consts import (  # noqa: E402
    LABEL_VOTE_WINDOW,
    LIVE_OBSERVED_TAIL,
    LIVE_SAMPLE_CAP,
    MERGE_SUSTAIN,
    PRED_VELOCITY_WINDOW,
)
from app.tracker_core._merge import track_quality_score  # noqa: E402

FRAME_W = 1920
FRAME_H = 1080
FPS = 6.7


@dataclass
class FakeDet:
    label: str
    score: float
    bbox: tuple[int, int, int, int]


def _parked_car(frames: int):
    """The same car, seen on every tick with a little detector jitter."""
    for i in range(frames):
        j = i % 3
        yield [FakeDet("car", 0.8 + 0.01 * j, (400 + j, 300, 700 + j, 520))]


def test_the_tail_covers_every_live_reader():
    """Pin the invariant, not today's numbers: a trimmed tail must still
    hold as many observed samples as the deepest tail reader takes."""
    assert LIVE_OBSERVED_TAIL >= PRED_VELOCITY_WINDOW
    assert LIVE_OBSERVED_TAIL >= MERGE_SUSTAIN
    assert LIVE_OBSERVED_TAIL >= LABEL_VOTE_WINDOW
    assert LIVE_SAMPLE_CAP >= LIVE_OBSERVED_TAIL


def test_a_subject_that_never_leaves_keeps_a_bounded_history():
    """THE regression test — the production call site."""
    lt = LiveTracker("cam_test")
    frames = 6 * LIVE_SAMPLE_CAP + 7
    for i, dets in enumerate(_parked_car(frames)):
        lt.step(dets, t_s=i * 0.15, fps=FPS, frame_w=FRAME_W, frame_h=FRAME_H)
    assert len(lt.state.active) == 1
    tr = lt.state.active[0]
    assert len(tr.samples) <= 2 * LIVE_SAMPLE_CAP + 1
    # The birth sample survives (the Simulieren panel's track age) and
    # the newest sample is the last tick.
    assert tr.samples[0]["f"] == tr.first_frame == 1
    assert tr.samples[0]["t"] == 0.0
    assert tr.samples[-1]["f"] == frames
    # Ranking a merge still counts the whole history.
    assert track_quality_score(tr) == frames * 100.0 + tr.best_score * 10.0


def test_the_post_clip_path_keeps_every_sample():
    state = TrackerState()
    frames = 3 * LIVE_SAMPLE_CAP
    for i, dets in enumerate(_parked_car(frames)):
        associate_detections(
            state,
            dets,
            frame_idx=i + 1,
            t_s=float(i),
            spawn_score=0.5,
            frame_w=FRAME_W,
            frame_h=FRAME_H,
        )
    assert len(state.active) == 1
    assert len(state.active[0].samples) == frames
    assert state.active[0].dropped_observed == 0


def test_a_long_miss_run_widens_the_tail_until_it_holds_enough_observations():
    """Five observations far apart, then a long predicted run: a fixed
    LIVE_SAMPLE_CAP tail would hold none of them."""
    tr = tracker_core.Track("abc123", "cat", 1)
    bbox = {"x1": 0, "y1": 0, "x2": 10, "y2": 10}
    frame = 0
    for _ in range(LIVE_OBSERVED_TAIL + 3):
        frame += 1
        tr.add_sample(frame, frame * 0.1, bbox, 0.9, "detect", "cat")
        for _ in range(LIVE_SAMPLE_CAP // 2):
            frame += 1
            tr.add_sample(frame, frame * 0.1, bbox, 0.5, "predicted")
    observed_before = [s for s in tr.samples if s["source"] == "detect"]
    _live_trim.trim_live_samples([tr])
    observed_after = [s for s in tr.samples if s["source"] == "detect"]
    assert observed_after[-LIVE_OBSERVED_TAIL:] == observed_before[-LIVE_OBSERVED_TAIL:]
    assert tr.samples[0] is observed_before[0]
    assert tr.dropped_observed + len(observed_after) == len(observed_before)


def _busy_garden(seed: int, frames: int):
    """Three subjects wandering, missed, relabelled and double-detected at
    random — enough to exercise spawn, match, age-out, re-id and merge."""
    rng = random.Random(seed)
    subjects = [
        {"x": rng.randint(100, 1500), "y": rng.randint(100, 800), "lbl": lbl}
        for lbl in ("person", "cat", "dog")
    ]
    for _ in range(frames):
        dets = []
        for s in subjects:
            s["x"] = min(1700, max(10, s["x"] + rng.randint(-25, 25)))
            s["y"] = min(900, max(10, s["y"] + rng.randint(-15, 15)))
            if rng.random() < 0.3:
                continue
            label = s["lbl"] if rng.random() > 0.1 else rng.choice(("person", "cat", "dog"))
            box = (s["x"], s["y"], s["x"] + 120, s["y"] + 160)
            dets.append(FakeDet(label, round(rng.uniform(0.3, 0.95), 3), box))
            if rng.random() < 0.15:
                dup = (box[0] + 6, box[1] + 4, box[2] + 6, box[3] + 4)
                dets.append(FakeDet(label, round(rng.uniform(0.5, 0.9), 3), dup))
        yield dets


def _trace(monkeypatch, cap: int, seed: int, frames: int) -> list:
    counter = itertools.count()
    monkeypatch.setattr(tracker_core, "short_id", lambda: "t%05d" % next(counter))
    monkeypatch.setattr(_live_trim, "LIVE_SAMPLE_CAP", cap)
    lt = LiveTracker("cam_test", grace_seconds=1.0)
    out = []
    for i, dets in enumerate(_busy_garden(seed, frames)):
        matches = lt.step_matches(dets, t_s=i * 0.15, fps=FPS, frame_w=FRAME_W, frame_h=FRAME_H)
        out.append(
            (
                [(tr.track_id, tr.label) for _d, tr in matches],
                [
                    (
                        tr.track_id,
                        tr.label,
                        tr.best_score,
                        tr.missed_windows,
                        tr.first_frame,
                        tr.last_frame,
                        tr.samples[-1],
                        track_quality_score(tr),
                    )
                    for tr in lt.state.active
                ],
                [(tr.track_id, tr.end_reason, tr.last_score) for tr in lt.state.closed],
            )
        )
    return out


def test_trimming_changes_no_tracking_decision(monkeypatch):
    """Same detections through a tracker that trims every few ticks and
    one that never trims: identical ids, labels, scores, closes, merges."""
    for seed in range(4):
        trimmed = _trace(monkeypatch, LIVE_OBSERVED_TAIL, seed, 1500)
        untrimmed = _trace(monkeypatch, 10**9, seed, 1500)
        assert trimmed == untrimmed, seed


def test_a_merge_still_keeps_the_id_with_the_longer_history(monkeypatch):
    """The old car's trimmed list is shorter than a young duplicate's,
    but its history is not — the old id must survive the merge."""
    monkeypatch.setattr(_live_trim, "LIVE_SAMPLE_CAP", LIVE_OBSERVED_TAIL)
    bbox = {"x1": 400, "y1": 300, "x2": 700, "y2": 520}
    old = tracker_core.Track("old000", "car", 1)
    for f in range(1, 1001):
        old.add_sample(f, f * 0.15, bbox, 0.8, "detect", "car")
        _live_trim.trim_live_samples([old])
    young = tracker_core.Track("young0", "car", 971)
    for f in range(971, 1001):
        young.add_sample(f, f * 0.15, bbox, 0.9, "detect", "car")
    assert len(old.samples) < len(young.samples)
    state = TrackerState(active=[young, old])
    tracker_core.merge_active_duplicates(state)
    assert [tr.track_id for tr in state.active] == ["old000"]
    assert young.end_reason == "merged"
