"""The 3 s camera-status poll must not run when nobody can see it.

`/api/cameras` makes the server assemble the effective config plus every
runtime's status. The poll fired regardless of a background tab, stacked
a second request on top of a slow first one, and fetched
`/api/system/telegram` on every round for a status strip that sits
hidden in the cam-edit Alerting tab nearly all of the time.
"""

from __future__ import annotations

import pytest

from ._node_js import NODE_AVAILABLE, NODE_MISSING_REASON
from ._node_js import run_js as _js

pytestmark = pytest.mark.skipif(not NODE_AVAILABLE, reason=NODE_MISSING_REASON)

# `fetch` records every URL; `/api/cameras` answers when the test says so.
_SETUP = """
const calls = [];
let release = null;
globalThis.fetch = (url) => {
  calls.push(String(url));
  if (String(url) === '/api/cameras') {
    return new Promise((res) => { release = () => res({
      ok: true, json: async () => ({ cameras: [] }) }); });
  }
  return new Promise(() => {});
};
globalThis.CSS = { escape: (s) => s };
let stripRects = [];
const strip = { getClientRects: () => stripRects };
const m = await import(JS + '/live-update.js');
document.getElementById = (id) => (id === 'alertStatusStrip' ? strip : null);
const settle = () => new Promise((r) => setTimeout(r, 0));
const count = (u) => calls.filter((c) => c === u).length;
"""


def test_a_background_tab_does_not_poll():
    out = _js(
        _SETUP
        + """
        document.hidden = true;
        await m._liveTick();
        console.log(JSON.stringify(calls));
        """
    )
    assert out == []


def test_a_slow_round_is_not_stacked_and_the_next_one_still_runs():
    out = _js(
        _SETUP
        + """
        document.hidden = false;
        const first = m._liveTick();
        await m._liveTick();
        const whileOut = count('/api/cameras');
        release();
        await first;
        const next = m._liveTick();
        await settle();
        const after = count('/api/cameras');
        release();
        await next;
        console.log(JSON.stringify({ whileOut, after }));
        """
    )
    assert out == {"whileOut": 1, "after": 2}


def test_a_hung_round_is_aborted_so_the_poll_recovers():
    """A request that never answers must not hold the busy flag for good."""
    out = _js(
        _SETUP
        + """
        document.hidden = false;
        const realSetTimeout = setTimeout;
        let abortRound = null;
        globalThis.setTimeout = (fn, ms) =>
          ms === m.LIVE_TICK_TIMEOUT_MS ? ((abortRound = fn), 0) : realSetTimeout(fn, ms);
        globalThis.fetch = (url, opt) => {
          calls.push(String(url));
          return new Promise((_res, rej) =>
            opt?.signal?.addEventListener('abort', () => rej(new Error('aborted'))));
        };
        const hung = m._liveTick();
        await m._liveTick();
        const whileHung = count('/api/cameras');
        abortRound();
        await hung;
        m._liveTick();
        await settle();
        console.log(JSON.stringify({ whileHung, after: count('/api/cameras') }));
        """
    )
    assert out == {"whileHung": 1, "after": 2}


def test_the_alert_strip_is_fetched_only_while_it_is_shown():
    out = _js(
        _SETUP
        + """
        document.hidden = false;
        const hidden = m._liveTick();
        release();
        await hidden;
        const whileHidden = count('/api/system/telegram');
        stripRects = [{}];
        const shown = m._liveTick();
        release();
        await shown;
        console.log(JSON.stringify({ whileHidden, whileShown: count('/api/system/telegram') }));
        """
    )
    assert out == {"whileHidden": 0, "whileShown": 1}
