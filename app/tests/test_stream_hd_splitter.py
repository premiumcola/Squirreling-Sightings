"""The HD stream cuts ffmpeg's MJPEG pipe into frames once per byte.

``stream_hd.mjpg`` pipes ``ffmpeg -f mjpeg`` output to the browser. The
old splitter appended each 8 KB read to an immutable ``bytes`` buffer and
searched it from the start again, so a 400 KB main-stream frame was
copied and scanned ~50 times. ``read(8192)`` also held a frame's last
bytes back until 8 KB of the NEXT frame had arrived. ``_JpegSplitter``
keeps one ``bytearray`` and resumes the end-marker search; the route
reads with ``read1``. These tests pin that the frames that come out are
exactly the frames that went in, however the pipe chops them.
"""

from __future__ import annotations

import io
import random
import subprocess
import types

import cv2
import numpy as np
import pytest

from app import app_state
from app.routes import streams
from app.routes.streams import _JpegSplitter

flask = pytest.importorskip("flask")

CAM = "reolink_rlc810a_hof_44"


def _jpegs(n, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        img = rng.integers(0, 255, (48, 64, 3), np.uint8)
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        assert ok
        out.append(buf.tobytes())
    return out


def _feed_all(chunks):
    sp = _JpegSplitter()
    frames = []
    for c in chunks:
        frames.extend(sp.feed(c))
    return frames


def _chop(data, sizes):
    pos, chunks = 0, []
    for size in sizes:
        chunks.append(data[pos : pos + size])
        pos += size
    chunks.append(data[pos:])
    return chunks


def test_whole_stream_in_one_read():
    frames = _jpegs(5)
    assert _feed_all([b"".join(frames)]) == frames


@pytest.mark.parametrize("seed", range(5))
def test_random_chop_points_yield_the_same_frames(seed):
    frames = _jpegs(6, seed)
    data = b"".join(frames)
    rnd = random.Random(seed)
    sizes = [rnd.choice((1, 2, 3, 7, 100, 4096)) for _ in range(len(data) // 50)]

    assert _feed_all(_chop(data, sizes)) == frames


def test_markers_split_across_reads():
    frames = _jpegs(2)
    data = b"".join(frames)
    # Cut inside the first frame's end marker and inside the second's start marker.
    eoi = len(frames[0]) - 1
    chunks = [data[:1], data[1:eoi], data[eoi : eoi + 2], data[eoi + 2 :]]

    assert _feed_all(chunks) == frames


def test_bytes_before_a_start_marker_are_dropped():
    frames = _jpegs(2)
    assert _feed_all([b"noise\x00\xff", frames[0], b"\x12\x34", frames[1]]) == frames


def test_incomplete_frame_is_held_back():
    frame = _jpegs(1)[0]
    sp = _JpegSplitter()
    assert sp.feed(frame[:-1]) == []
    assert sp.feed(frame[-1:]) == [frame]


class _FakeProc:
    def __init__(self, data, cmd, kw):
        self.stdout = io.BufferedReader(io.BytesIO(data))
        self.cmd = cmd
        self.kw = kw
        self.killed = False

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


def _serve_hd(monkeypatch, frames):
    procs = []

    def fake_popen(cmd, **kw):
        procs.append(_FakeProc(b"".join(frames), cmd, kw))
        return procs[-1]

    class _Rt:
        viewers = 0

        def add_viewer(self):
            self.viewers += 1

        def remove_viewer(self):
            self.viewers -= 1

    rt = _Rt()
    settings = types.SimpleNamespace(
        get_camera=lambda cid: {"rtsp_url": "rtsp://192.0.2.44/h264Preview_01_main"}
    )
    monkeypatch.setattr(streams, "_FFMPEG_AVAILABLE", True)
    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(app_state, "settings", settings, raising=False)
    monkeypatch.setattr(app_state, "runtimes", {CAM: rt}, raising=False)
    app = flask.Flask(__name__)
    app.register_blueprint(streams.bp)

    body = app.test_client().get(f"/api/camera/{CAM}/stream_hd.mjpg").data
    return body, procs, rt


def test_hd_route_streams_ffmpeg_frames_and_cleans_up(monkeypatch):
    frames = _jpegs(3)
    body, procs, rt = _serve_hd(monkeypatch, frames)

    assert body == b"--frame\r\n" + b"".join(streams._mjpeg_part(f) for f in frames)
    assert procs[0].killed
    assert rt.viewers == 0


def test_hd_ffmpeg_never_reads_the_server_stdin(monkeypatch):
    # Without -nostdin ffmpeg polls stdin for keyboard commands; run from a
    # terminal it takes keystrokes meant for the server and alters tty modes.
    _, procs, _ = _serve_hd(monkeypatch, _jpegs(1))

    assert "-nostdin" in procs[0].cmd
    assert procs[0].kw["stdin"] is subprocess.DEVNULL
