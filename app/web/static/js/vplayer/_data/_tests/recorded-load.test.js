// ─── vplayer/_data/_tests/recorded-load.test.js ────────────────────────────
// loadRecorded opens a clip with two requests — the tracks sidecar and,
// for a narrow item, the /api/event/<id> lookup. They do not depend on
// each other, so the second must not wait for the first to land: every
// open would otherwise pay a whole extra round trip before the panel,
// the lanes and the boxes could paint.
//
// The module chain reaches the old lightbox, which touches the DOM at
// import time, so a minimal absorbing stand-in goes onto globalThis
// BEFORE the dynamic import.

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

const { loadRecorded } = await import('../recorded.js');

// A fetch whose answers are released by hand, so the test can look at
// what was requested while nothing has come back yet.
function deferredFetch() {
  const calls = [];
  const fetchStub = (url) =>
    new Promise((resolve) => {
      calls.push({ url, resolve });
    });
  const answer = (part, body, status = 200) => {
    const c = calls.find((x) => x.url.includes(part));
    c.resolve({ ok: status === 200, status, json: async () => body });
  };
  return { calls, fetchStub, answer };
}

const tick = () => new Promise((r) => setTimeout(r, 0));

test('a narrow item asks for the sidecar and the lookup at the same time', async () => {
  const { calls, fetchStub, answer } = deferredFetch();
  globalThis.fetch = fetchStub;
  const item = { event_id: 'evt_par_1', video_relpath: 'motion_detection/cam/d/evt_par_1.mp4' };
  const done = loadRecorded(item);
  await tick();
  assert.equal(calls.length, 2, 'both requests are in flight before either answers');
  assert.ok(calls.some((c) => c.url.includes('evt_par_1.tracks.json?_t=')));
  assert.ok(calls.some((c) => c.url === '/api/event/evt_par_1'));

  answer('/api/event/', { provenance: { mode: 'x' }, whole_clip: { video_relpath: 'w.mp4' } });
  answer('.tracks.json', { tracks: [{ samples: [] }] });
  const out = await done;
  assert.deepEqual(out.provenance, { mode: 'x' });
  assert.deepEqual(out.item.whole_clip, { video_relpath: 'w.mp4' });
  assert.equal(out.item.event_id, 'evt_par_1');
  assert.equal(out.tracks.tracks.length, 1);
  assert.equal(out.tracks.tracks[0]._num, 1, 'the shared fetcher still stamps the track');
});

test('an item that already carries provenance spends only the sidecar request', async () => {
  const { calls, fetchStub, answer } = deferredFetch();
  globalThis.fetch = fetchStub;
  const item = {
    event_id: 'evt_par_2',
    video_relpath: 'motion_detection/cam/d/evt_par_2.mp4',
    provenance: { mode: 'own' },
  };
  const done = loadRecorded(item);
  await tick();
  assert.equal(calls.length, 1);
  answer('.tracks.json', { tracks: [] });
  const out = await done;
  assert.equal(out.item, item, 'nothing recovered, so no copy');
  assert.deepEqual(out.provenance, { mode: 'own' });
});

test('a failed lookup still lets the clip open with its tracks', async () => {
  const { fetchStub, answer } = deferredFetch();
  globalThis.fetch = fetchStub;
  const item = { event_id: 'evt_par_3', video_relpath: 'motion_detection/cam/d/evt_par_3.mp4' };
  const done = loadRecorded(item);
  await tick();
  answer('/api/event/', null, 500);
  answer('.tracks.json', { tracks: [] });
  const out = await done;
  assert.equal(out.item, item);
  assert.equal(out.provenance, null);
  assert.deepEqual(out.tracks.tracks, []);
});
