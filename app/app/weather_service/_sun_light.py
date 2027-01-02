"""Is the sunrise or sunset actually worth looking at?

Roman, 02.01.2027: „ist ein schöner sonnenaufgang untergang überhaupt
drauf - goldene stunde?!". Until then the only score was the cloud cover
from the weather service, which cannot answer that: on 31.12.2026 it
reported 100 % cloud, and the meadow still glowed for ten minutes.

So the pictures themselves are measured. What counts is the share of
bright pixels that are clearly yellow, orange, red or pink. The sky alone
would not do: both cameras expose for the garden, so most skies are plain
white, and the golden hour shows on trees and grass instead.

Checked against 120 mornings and evenings of both cameras (September to
January), judged by eye first. Three things that could have fooled it do
not: autumn leaves and dry winter grass measure 0.0 at noon, lamps only
light up frames that are too dark to count, and a smeared frame gives
itself away by colours no garden has.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Iterator
from pathlib import Path

import cv2
import numpy as np

from ._consts import _atomic_write_json, log
from ._sighting_files import sibling

#: Raise it when the measurement changes — the sweep then rates again.
LIGHT_VERSION = 1

#: Samples per video. A 75-minute window gives one about every 50 s.
_SAMPLES = 90
_SIZE = (256, 144)
#: Rows with the camera's own clock, top and bottom.
_MARGIN = 12

#: A frame darker than this (median lightness) is night: lamps, not sun.
_NIGHT_L = 22.0
_MIN_L = 60.0
_MIN_CHROMA = 20.0
#: Hue angle in Lab: -25° is pink, 90° is yellow, grass starts at ~100°.
_HUE = (-25.0, 90.0)

#: A decoding error paints glaring cyan, blue and magenta. 1,948 real
#: frames had at most 0.003 % of that, the smeared ones 0.4 to 1.2 %.
_GLARE_CHROMA = 65.0
_GLARE_MAX = 0.05

#: Share of golden pixels (percent) that means rating 0 and rating 100.
#: Logarithmic in between: a sun on the horizon colours 1 % of the
#: picture, a lit forest edge 4 %, and both are beautiful.
_SHARE_0, _SHARE_100 = 0.1, 4.0

GOLDEN_FROM = 50
HINT_FROM = 20


def golden_share(frame: np.ndarray) -> float:
    """Percent of the picture that glows golden; 0 for a night frame and
    for one the decoder smeared."""
    small = cv2.resize(frame, _SIZE, interpolation=cv2.INTER_AREA)[_MARGIN:-_MARGIN]
    lab = cv2.cvtColor(small.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)
    light, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    if np.median(light) < _NIGHT_L:
        return 0.0
    hue = np.degrees(np.arctan2(b, a))
    chroma = np.hypot(a, b)
    glare = (chroma >= _GLARE_CHROMA) & ((hue < _HUE[0]) | (hue > 140.0))
    if glare.mean() * 100.0 > _GLARE_MAX:
        return 0.0
    golden = (light >= _MIN_L) & (chroma >= _MIN_CHROMA)
    golden &= (hue > _HUE[0]) & (hue < _HUE[1])
    return float(golden.mean()) * 100.0


def _rating(share: float) -> int:
    if share <= _SHARE_0:
        return 0
    scale = math.log(share / _SHARE_0) / math.log(_SHARE_100 / _SHARE_0)
    return round(100 * min(1.0, scale))


def light_level(rating: int | None) -> str:
    if rating is None:
        return "unknown"
    if rating >= GOLDEN_FROM:
        return "golden"
    return "hint" if rating >= HINT_FROM else "plain"


def rate_light(samples: Iterable[tuple[float, np.ndarray]], window_min: float = 0.0) -> dict:
    """Rate ``(position 0..1, frame)`` samples of one sun video."""
    points = [(pos, golden_share(frame)) for pos, frame in samples]
    result = {"v": LIGHT_VERSION, "rating": None, "level": "unknown"}
    if len(points) < 3:
        return result
    shares = np.array([share for _, share in points])
    # Median of three neighbours: a single odd frame never makes a sunset.
    held = np.median(np.stack([shares[:-2], shares[1:-1], shares[2:]]), axis=0)
    best = int(held.argmax())
    rating = _rating(float(held[best]))
    result.update(rating=rating, level=light_level(rating), best_at=round(points[best + 1][0], 3))
    glowing = float(np.mean([_rating(float(s)) >= HINT_FROM for s in held]))
    if window_min and glowing:
        result["minutes"] = max(1, round(glowing * float(window_min)))
    return result


def _sample_indices(total: int) -> list[int]:
    return sorted({int(i) for i in np.linspace(0, total - 1, min(total, _SAMPLES))})


def image_samples(images: list[Path]) -> Iterator[tuple[float, np.ndarray]]:
    """Samples from the still frames a video is encoded from."""
    for i in _sample_indices(len(images)) if images else ():
        frame = cv2.imread(str(images[i]), cv2.IMREAD_REDUCED_COLOR_4)
        if frame is not None:
            yield i / max(1, len(images) - 1), frame


def video_samples(mp4: Path) -> Iterator[tuple[float, np.ndarray]]:
    """Samples from a finished video. Reads it front to back: seeking in
    a damaged file ends the walk, a plain grab just skips the bad part."""
    cap = cv2.VideoCapture(str(mp4))
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        wanted = set(_sample_indices(total)) if total > 0 else set()
        index = 0
        while wanted and cap.grab():
            if index in wanted:
                ok, frame = cap.retrieve()
                if ok and frame is not None:
                    yield index / max(1, total - 1), frame
            index += 1
    finally:
        cap.release()


def rate_images(images: list[Path], window_min: float) -> dict:
    """Rate a fresh video from its still frames. Never raises: the video
    is already on disk, and without its manifest nobody would find it."""
    try:
        return rate_light(image_samples(images), window_min)
    except Exception as e:
        log.warning("[weather] light rating of %d frames failed: %s", len(images), e)
        return {"v": LIGHT_VERSION, "rating": None, "level": "unknown"}


def best_image(images: list[Path], light: dict) -> Path:
    """The frame for the preview: the most golden one, else the middle."""
    if light["level"] in ("golden", "hint"):
        return images[round(light["best_at"] * (len(images) - 1))]
    return images[len(images) // 2]


def light_score(light: dict, cloud_cover: float | None) -> float:
    """The manifest's ``score`` in the sun domain 0.5–1.0 (see
    ``_consts.SCORE_DOMAIN_BY_PREFIX``). The cloud cover only answers when
    the pictures could not."""
    if light.get("rating") is not None:
        return round(0.5 + 0.5 * light["rating"] / 100.0, 3)
    if cloud_cover is None:
        return 0.6
    return round(0.5 + 0.5 * (1.0 - float(cloud_cover) / 100.0), 3)


def rate_manifest(manifest: Path) -> dict | None:
    """Rate the video behind ``manifest`` and store the result in it.

    Reads the file again right before writing, so a pin set while the
    video was being measured survives. None when there is no video.
    """
    mp4 = sibling(manifest, ".mp4")
    try:
        entry = json.loads(manifest.read_text(encoding="utf-8"))
        if mp4.stat().st_size <= 0:
            return None
        light = rate_light(video_samples(mp4), entry.get("window_min") or 0.0)
        entry = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("[weather] light rating %s: %s", manifest.name, e)
        return None
    cloud = (entry.get("api_snapshot") or {}).get("cloud_cover")
    entry["light"] = light
    entry["score"] = entry["severity"] = light_score(light, cloud)
    _atomic_write_json(manifest, entry)
    log.info("[weather] light %s: %s (%s)", manifest.stem, light["level"], light["rating"])
    return entry


def rate_missing(entries: Iterable[tuple[Path, dict]]) -> int:
    """Rate every sun video that has no current rating yet."""
    done = 0
    for manifest, entry in entries:
        if (entry.get("light") or {}).get("v") == LIGHT_VERSION:
            continue
        if rate_manifest(manifest) is not None:
            done += 1
    return done
