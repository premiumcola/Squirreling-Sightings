"""The live modal's detection poll must rest while the tab is hidden.

Every tick is a POST to `/test-detection`, i.e. a full server-side
inference on the camera's current frame, about once a second. With the
modal left open in a background tab nobody sees the boxes, yet the poll
kept the detector busy until the modal was closed.
"""

from __future__ import annotations

import pytest

from ._node_js import NODE_AVAILABLE, NODE_MISSING_REASON
from ._node_js import run_js as _js

pytestmark = pytest.mark.skipif(not NODE_AVAILABLE, reason=NODE_MISSING_REASON)

# Timers are queued instead of run, so the test steps the poll by hand.
_SETUP = """
const calls = [];
globalThis.fetch = (url) => {
  calls.push(String(url));
  return Promise.resolve({ json: async () => ({ ok: false }) });
};
const m = await import(JS + '/chrome/live-view.js');
const timers = [];
globalThis.setTimeout = (fn) => { timers.push(fn); return timers.length; };
globalThis.clearTimeout = () => {};
const step = async () => { await timers.shift()(); };
const probes = () => calls.filter((u) => u.includes('/test-detection')).length;
"""


def test_a_hidden_tab_skips_the_inference_but_keeps_the_loop_alive():
    out = _js(
        _SETUP
        + """
        m.openLiveView('cam_a', 'A');
        document.hidden = true;
        await step();
        await step();
        const whileHidden = probes();
        const stillScheduled = timers.length;
        document.hidden = false;
        await step();
        console.log(JSON.stringify({ whileHidden, stillScheduled, after: probes() }));
        """
    )
    assert out == {"whileHidden": 0, "stillScheduled": 1, "after": 1}
