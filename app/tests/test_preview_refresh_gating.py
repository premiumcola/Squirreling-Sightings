"""The 5 fps tile preview loop must only ask for frames someone can see.

Every bump of a tile's `src` is one snapshot.jpg request and one full
JPEG encode on the server. The loop used to bump every loaded tile every
200 ms, no matter what:

* while the previous request was still in flight — the browser cancels
  it, the server does not, so on a link slower than 200 ms the tile never
  painted a frame while the server encoded five a second;
* while the dashboard was scrolled out of view (it stays in the DOM
  under Mediathek, Statistik and Einstellungen).
"""

from __future__ import annotations

import pytest

from ._node_js import NODE_AVAILABLE, NODE_MISSING_REASON
from ._node_js import run_js as _js

pytestmark = pytest.mark.skipif(not NODE_AVAILABLE, reason=NODE_MISSING_REASON)

# A controllable clock, one grid with tiles, and an IntersectionObserver
# whose callback the test fires by hand.
_SETUP = """
let NOW = 1000000;
Date.now = () => NOW;
const io = { cb: null, observed: [], unobserved: [] };
globalThis.IntersectionObserver = class {
  constructor(cb) { io.cb = cb; }
  observe(t) { io.observed.push(t); }
  unobserve(t) { io.unobserved.push(t); }
  disconnect() {}
};
const tile = (camId, extra = {}) => ({
  dataset: {}, style: {}, isConnected: true, naturalWidth: 0, naturalHeight: 0,
  previousElementSibling: null,
  src: `/api/camera/${camId}/snapshot.jpg?t=1`,
  classList: { add() {} },
  closest: (sel) => (sel === '[data-camid]' ? { dataset: { camid: camId } } : null),
  ...extra,
});
let tiles = [];
document.hidden = false;
document.getElementById = (id) =>
  id === 'cameraCards' ? { querySelectorAll: () => tiles } : null;
const poll = await import(JS + '/dashboard/snapshot-poll.js');
const m = await import(JS + '/dashboard/preview-refresh.js');
"""


def test_a_tile_waits_for_its_frame_before_asking_again():
    out = _js(
        _SETUP
        + """
        const a = tile('cam_a');
        tiles = [a];
        m._previewTick();
        const first = a.src;
        NOW += 200; m._previewTick();
        NOW += 200; m._previewTick();
        const whilePending = a.src;
        poll._cvImgLoaded(a);
        NOW += 200; m._previewTick();
        console.log(JSON.stringify({
          bumped: first !== '/api/camera/cam_a/snapshot.jpg?t=1',
          heldWhilePending: whilePending === first,
          bumpedAfterLoad: a.src !== first,
        }));
        """
    )
    assert out == {"bumped": True, "heldWhilePending": True, "bumpedAfterLoad": True}


def test_a_lost_request_is_reissued_after_the_stale_window():
    out = _js(
        _SETUP
        + """
        const a = tile('cam_a');
        tiles = [a];
        m._previewTick();
        const first = a.src;
        NOW += m.PREVIEW_STALE_MS - 1; m._previewTick();
        const justBefore = a.src;
        NOW += 1; m._previewTick();
        console.log(JSON.stringify({ held: justBefore === first, reissued: a.src !== first }));
        """
    )
    assert out == {"held": True, "reissued": True}


def test_an_off_screen_tile_is_not_polled_until_it_scrolls_back():
    out = _js(
        _SETUP
        + """
        const a = tile('cam_a');
        tiles = [a];
        m._previewTick();
        poll._cvImgLoaded(a);
        io.cb([{ target: a, isIntersecting: false }]);
        const parked = a.src;
        NOW += 200; m._previewTick();
        NOW += 200; m._previewTick();
        const stillParked = a.src === parked;
        io.cb([{ target: a, isIntersecting: true }]);
        NOW += 200; m._previewTick();
        console.log(JSON.stringify({ stillParked, resumed: a.src !== parked }));
        """
    )
    assert out == {"stillParked": True, "resumed": True}


def test_hd_and_dead_tiles_are_still_skipped():
    out = _js(
        _SETUP
        + """
        const hd = tile('cam_hd');
        hd.dataset.hdMode = '1';
        hd.src = '/api/camera/cam_hd/stream_hd.mjpg';
        const dead = tile('cam_dead');
        poll._camImgRetry(dead);
        poll._camImgRetry(dead);
        delete dead.dataset.snapSent;
        tiles = [hd, dead];
        m._previewTick();
        console.log(JSON.stringify({
          hd: hd.src === '/api/camera/cam_hd/stream_hd.mjpg',
          dead: dead.src === '/api/camera/cam_dead/snapshot.jpg?t=1',
        }));
        """
    )
    assert out == {"hd": True, "dead": True}


def test_a_backing_off_retry_owns_the_tile():
    """The loop must not fire its own requests between an error and the retry."""
    out = _js(
        _SETUP
        + """
        const a = tile('cam_a');
        tiles = [a];
        m._previewTick();
        poll._cvImgLoaded(a);
        NOW += 200; m._previewTick();
        const failed = a.src;
        poll._camImgRetry(a);
        NOW += 200; m._previewTick();
        console.log(JSON.stringify(a.src === failed));
        """
    )
    assert out is True


def test_replaced_tiles_are_unobserved():
    out = _js(
        _SETUP
        + """
        const old = tile('cam_a');
        tiles = [old];
        m._previewTick();
        old.isConnected = false;
        const fresh = tile('cam_a');
        tiles = [fresh];
        NOW += 200; m._previewTick();
        console.log(JSON.stringify({
          unobservedOld: io.unobserved.includes(old),
          observedFresh: io.observed.includes(fresh),
          observedCount: io.observed.length,
        }));
        """
    )
    assert out == {"unobservedOld": True, "observedFresh": True, "observedCount": 2}
