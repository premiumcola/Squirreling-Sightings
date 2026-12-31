"""``stream.mjpg`` writes a part only when the runtime has a new frame.

The generator polls ``snapshot_jpeg`` 25 times a second, but the
sub-stream delivers ~15 frames and the main loop far fewer. Before this
every poll was written to the socket, so each viewer received the same
JPEG several times over. Now an unchanged frame (the same bytes object,
see ``test_snapshot_jpeg_cache``) is skipped and only re-sent once a
second as a keepalive. Each part carries its closing boundary, so the
browser shows a frame on arrival rather than when the next one comes.
"""

from __future__ import annotations

import types

import pytest

from app import app_state
from app.routes import streams

flask = pytest.importorskip("flask")

CAM = "reolink_rlc810a_garten_23"


class _Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    def sleep(self, dt):
        self.t += dt


class _Rt:
    def __init__(self):
        self.current = b"\xff\xd8A\xff\xd9"
        self.calls = 0
        self.viewers = 0

    def snapshot_jpeg(self, quality=88):
        self.calls += 1
        return self.current

    def add_viewer(self):
        self.viewers += 1

    def remove_viewer(self):
        self.viewers -= 1


@pytest.fixture
def stream(monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(
        streams, "_time", types.SimpleNamespace(monotonic=clock.monotonic, sleep=clock.sleep)
    )
    rt = _Rt()
    monkeypatch.setattr(app_state, "runtimes", {CAM: rt}, raising=False)
    app = flask.Flask(__name__)
    app.register_blueprint(streams.bp)
    resp = app.test_client().get(f"/api/camera/{CAM}/stream.mjpg")
    yield rt, clock, iter(resp.response)
    resp.close()


def test_unchanged_frame_is_sent_once_then_only_as_keepalive(stream):
    rt, clock, parts = stream
    assert next(parts) == b"--frame\r\n"
    first = next(parts)
    t_first, calls_first = clock.t, rt.calls

    again = next(parts)

    assert again == first
    assert clock.t - t_first >= streams._MJPEG_KEEPALIVE_S
    # ~25 polls in that second, none of them written.
    assert rt.calls - calls_first >= 20


def test_new_frame_goes_out_on_the_next_poll(stream):
    rt, _, parts = stream
    next(parts)
    next(parts)
    calls = rt.calls
    rt.current = b"\xff\xd8B\xff\xd9"

    part = next(parts)

    assert rt.calls - calls == 1
    assert b"\xff\xd8B\xff\xd9" in part


def test_part_is_closed_by_its_boundary(stream):
    rt, _, parts = stream
    next(parts)
    part = next(parts)

    assert part == (
        b"Content-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(rt.current)
        + rt.current
        + b"\r\n--frame\r\n"
    )


def test_closing_the_response_releases_the_viewer(monkeypatch):
    rt = _Rt()
    monkeypatch.setattr(app_state, "runtimes", {CAM: rt}, raising=False)
    app = flask.Flask(__name__)
    app.register_blueprint(streams.bp)
    resp = app.test_client().get(f"/api/camera/{CAM}/stream.mjpg")
    parts = iter(resp.response)
    next(parts)
    next(parts)
    assert rt.viewers == 1

    resp.close()

    assert rt.viewers == 0
