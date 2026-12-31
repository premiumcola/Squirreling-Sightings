"""``snapshot_jpeg`` encodes each frame buffer once per quality.

``stream.mjpg`` calls ``snapshot_jpeg(quality=82)`` 25 times a second for
every connected viewer, and the dashboard polls ``snapshot.jpg`` on top.
The frame buffers only change when a loop assigns a new array, so before
this every viewer re-encoded the same picture again and again. The
encode counter below pins the reuse; the content checks pin that a new
frame, or another quality, is still encoded fresh.
"""

from __future__ import annotations

import threading

import cv2
import numpy as np

from app.camera_runtime import _status
from app.camera_runtime._status import StatusMixin


class _Rt(StatusMixin):
    def __init__(self):
        self.lock = threading.Lock()
        self.frame = None
        self.preview = None
        self._preview_frame = None
        self._snapshot_jpeg_cache = {}


def _count_encodes(monkeypatch):
    calls = []
    real = cv2.imencode

    def counting(ext, img, params):
        calls.append(img)
        return real(ext, img, params)

    monkeypatch.setattr(_status.cv2, "imencode", counting)
    return calls


def _decode(data):
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def test_same_frame_is_encoded_once_for_many_viewers(monkeypatch):
    calls = _count_encodes(monkeypatch)
    rt = _Rt()
    rt._preview_frame = np.full((36, 64, 3), 120, np.uint8)

    first = rt.snapshot_jpeg(quality=82)
    for _ in range(24):
        assert rt.snapshot_jpeg(quality=82) is first

    assert len(calls) == 1


def test_new_frame_object_is_encoded_again(monkeypatch):
    calls = _count_encodes(monkeypatch)
    rt = _Rt()
    rt._preview_frame = np.full((36, 64, 3), 20, np.uint8)
    dark = rt.snapshot_jpeg(quality=82)

    rt._preview_frame = np.full((36, 64, 3), 230, np.uint8)
    bright = rt.snapshot_jpeg(quality=82)

    assert len(calls) == 2
    assert _decode(dark).mean() < 40
    assert _decode(bright).mean() > 210


def test_each_quality_keeps_its_own_entry(monkeypatch):
    calls = _count_encodes(monkeypatch)
    rt = _Rt()
    rt._preview_frame = np.random.default_rng(0).integers(0, 255, (36, 64, 3), np.uint8)

    q82 = rt.snapshot_jpeg(quality=82)
    q88 = rt.snapshot_jpeg()
    assert rt.snapshot_jpeg(quality=82) is q82
    assert rt.snapshot_jpeg() is q88

    assert len(calls) == 2


def test_priority_and_empty_buffers_unchanged():
    rt = _Rt()
    assert rt.snapshot_jpeg() is None

    rt.frame = np.full((36, 64, 3), 10, np.uint8)
    assert _decode(rt.snapshot_jpeg()).mean() < 30

    rt.preview = np.full((36, 64, 3), 128, np.uint8)
    assert 100 < _decode(rt.snapshot_jpeg()).mean() < 160

    rt._preview_frame = np.full((36, 64, 3), 240, np.uint8)
    assert _decode(rt.snapshot_jpeg()).mean() > 220
