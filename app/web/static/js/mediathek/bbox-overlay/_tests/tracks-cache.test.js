// ─── mediathek/bbox-overlay/_tests/tracks-cache.test.js ────────────────────
// _fetchTracks keeps one answer per event so a re-open does not fetch the
// sidecar again. Which answers are kept is the point: a payload and a 404
// (the clip has no sidecar) are facts about the clip; a 5xx or a dropped
// connection is not, and keeping it hid the clip's boxes — in the old
// lightbox and the player alike — until the page was reloaded.
//
// The module chain touches the DOM at import time, so a minimal
// absorbing stand-in goes onto globalThis BEFORE the dynamic import.

import { test } from 'node:test';
import assert from 'node:assert/strict';

const noop = () => {};
const absorb = () =>
  new Proxy(function () {}, {
    get: (_t, k) => (k === Symbol.toPrimitive ? () => '' : absorb()),
    apply: () => absorb(),
    set: () => true,
  });
globalThis.window = {
  addEventListener: noop,
  matchMedia: () => ({ matches: false, addEventListener: noop }),
  location: { search: '' },
};
globalThis.document = {
  getElementById: () => absorb(),
  addEventListener: noop,
  querySelector: () => null,
  querySelectorAll: () => [],
  createElement: () => absorb(),
  body: absorb(),
  documentElement: absorb(),
};
globalThis.localStorage = { getItem: () => null, setItem: noop };

const { _fetchTracks } = await import('../fetcher.js');

const itemFor = (eid) => ({ event_id: eid, video_relpath: `motion_detection/cam/d/${eid}.mp4` });

// Answers queued per test; every call is counted.
function scriptedFetch(answers) {
  const seen = [];
  globalThis.fetch = async (url) => {
    seen.push(url);
    const a = answers.shift();
    if (a instanceof Error) throw a;
    return { ok: a.status === 200, status: a.status, json: async () => a.body };
  };
  return seen;
}

test('a server error is not remembered — the next open asks again', async () => {
  const seen = scriptedFetch([
    { status: 503 },
    { status: 200, body: { tracks: [{ samples: [] }] } },
  ]);
  const item = itemFor('evt_tc_503');
  assert.equal(await _fetchTracks(item), null);
  const second = await _fetchTracks(item);
  assert.equal(seen.length, 2);
  assert.equal(second.tracks.length, 1);
});

test('a dropped connection is not remembered either', async () => {
  const seen = scriptedFetch([new Error('network down'), { status: 200, body: { tracks: [] } }]);
  const item = itemFor('evt_tc_net');
  assert.equal(await _fetchTracks(item), null);
  assert.deepEqual((await _fetchTracks(item)).tracks, []);
  assert.equal(seen.length, 2);
});

test('a 404 is the clip having no sidecar, and is kept', async () => {
  const seen = scriptedFetch([{ status: 404 }]);
  const item = itemFor('evt_tc_404');
  assert.equal(await _fetchTracks(item), null);
  assert.equal(await _fetchTracks(item), null);
  assert.equal(seen.length, 1);
});

test('a payload is kept and served from the cache', async () => {
  const seen = scriptedFetch([{ status: 200, body: { tracks: [{ samples: [] }] } }]);
  const item = itemFor('evt_tc_ok');
  const first = await _fetchTracks(item);
  assert.equal(await _fetchTracks(item), first);
  assert.equal(seen.length, 1);
});
