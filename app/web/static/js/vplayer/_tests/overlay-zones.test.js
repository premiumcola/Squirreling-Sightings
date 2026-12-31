// ─── vplayer/_tests/overlay-zones.test.js ──────────────────────────────────
// Die Zonen-Leinwand wird nur neu gemalt, wenn sich ihr Bild ändert.
//
// Der Defekt: der Maler hängt am Abspielkopf. Solange ein Clip läuft,
// ruft vplayer/index.js `repaintAt` in jedem Animationsframe, und jeder
// Aufruf hat die Leinwand der Zonen und Masken neu dimensioniert (das
// leert sie und holt einen frischen Pixelpuffer) und die Polygone
// komplett neu gezeichnet — obwohl die für die ganze Sitzung dieselben
// sind. Dazu kam ein getBoundingClientRect direkt nach dem innerHTML der
// Kästen, also ein erzwungenes Layout pro Frame.
//
// Festgenagelt wird: sechzig Frames ohne Änderung = genau EIN
// Zeichenvorgang; jede echte Änderung (Bildgröße, Pixeldichte, Schalter,
// geleerte Ebene) malt wieder.

import { test } from 'node:test';
import assert from 'node:assert/strict';

/** Eine Leinwand, die Größenänderungen und Löschvorgänge zählt. */
function _canvas(count) {
  let w = 0;
  let h = 0;
  const ctx = new Proxy(
    {},
    {
      get: (_t, k) =>
        k === 'clearRect'
          ? () => {
              count.draws += 1;
            }
          : () => {},
      set: () => true,
    },
  );
  return {
    get width() {
      return w;
    },
    set width(v) {
      count.resizes += 1;
      w = v;
    },
    get height() {
      return h;
    },
    set height(v) {
      h = v;
    },
    getContext: () => ctx,
  };
}

function _host() {
  return {
    _html: '',
    firstElementChild: null,
    get firstChild() {
      return this.firstElementChild;
    },
    get innerHTML() {
      return this._html;
    },
    set innerHTML(v) {
      this._html = v;
      if (v === '') this.firstElementChild = null;
    },
    getBoundingClientRect() {
      throw new Error('die Zonen-Ebene darf ihr Layout nicht abfragen');
    },
    appendChild(c) {
      this.firstElementChild = c;
    },
  };
}

function _install(count) {
  globalThis.window = { devicePixelRatio: 2 };
  globalThis.document = {
    createElement: () => _canvas(count),
    createElementNS: () => ({ _html: '', setAttribute() {}, innerHTML: '' }),
  };
}

const POLYS = {
  zones: [
    {
      points: [
        [0, 0],
        [500, 0],
        [500, 400],
      ],
    },
  ],
  masks: [],
};
const SRC = { w: 960, h: 540 };
const BOX = { w: 800, h: 450 };
const ON = { zones: true, masks: true };

const { paintZones } = await import('../_overlay-zones.js');

test('sechzig unveränderte Frames malen die Leinwand genau einmal', () => {
  const count = { draws: 0, resizes: 0 };
  _install(count);
  const host = _host();
  for (let i = 0; i < 60; i++) paintZones(host, POLYS, SRC, ON, { ...BOX });
  assert.equal(count.draws, 1, 'ein Zeichenvorgang für sechzig Frames');
  assert.equal(count.resizes, 1, 'eine Größenänderung für sechzig Frames');
  assert.equal(host.firstElementChild.width, 1600, 'Breite × Pixeldichte');
});

test('jede echte Änderung malt neu', () => {
  const count = { draws: 0, resizes: 0 };
  _install(count);
  const host = _host();
  paintZones(host, POLYS, SRC, ON, BOX);
  paintZones(host, POLYS, SRC, ON, { w: 375, h: 211 });
  assert.equal(count.draws, 2, 'neue Bildgröße (Drehung, Panel klappt auf)');
  window.devicePixelRatio = 3;
  paintZones(host, POLYS, SRC, ON, { w: 375, h: 211 });
  assert.equal(count.draws, 3, 'neue Pixeldichte (Fenster auf anderen Bildschirm)');
  paintZones(host, POLYS, { w: 1920, h: 1080 }, ON, { w: 375, h: 211 });
  assert.equal(count.draws, 4, 'neue Quellgröße');
  paintZones(host, POLYS, { w: 1920, h: 1080 }, { zones: false, masks: true }, { w: 375, h: 211 });
  assert.equal(host.firstElementChild, null, 'Zonen aus und keine Masken: die Ebene ist leer');
  paintZones(host, POLYS, { w: 1920, h: 1080 }, ON, { w: 375, h: 211 });
  assert.equal(count.draws, 5, 'wieder eingeschaltet: frische Leinwand, frisch gemalt');
});

test('eine von außen geleerte Ebene wird wieder gemalt', () => {
  const count = { draws: 0, resizes: 0 };
  _install(count);
  const host = _host();
  paintZones(host, POLYS, SRC, ON, BOX);
  host.innerHTML = '';
  paintZones(host, POLYS, SRC, ON, BOX);
  assert.equal(count.draws, 2);
  assert.ok(host.firstElementChild, 'die Leinwand ist wieder da');
});

test('ohne Bildgröße oder Quelle bleibt die Ebene leer', () => {
  const count = { draws: 0, resizes: 0 };
  _install(count);
  const host = _host();
  paintZones(host, POLYS, null, ON, BOX);
  paintZones(host, POLYS, SRC, ON, { w: 0, h: 0 });
  assert.equal(count.draws, 0);
  assert.equal(host.firstElementChild, null);
});

test('der Maler hält die Leinwand über den Abspielkopf hinweg stehen', async () => {
  const count = { draws: 0, resizes: 0 };
  _install(count);
  const { state } = await import('../../core/state.js');
  state.cameras = [{ id: 'cam_z', zones: POLYS.zones, masks: [] }];
  const { mountOverlayPainter } = await import('../_overlay-paint.js');
  const stage = {
    layers: { boxes: _host(), trails: _host(), zones: _host() },
    video: { paused: false, ended: false },
    media: { videoWidth: 960, videoHeight: 540 },
    rect: () => ({ x: 0, y: 0, ...BOX, scale: 1 }),
    chrome: () => [],
    onRefit: () => () => {},
  };
  const painter = mountOverlayPainter(stage, {
    flags: { showOverlays: true, live: false },
    overlays: { bboxes: true, trails: false, zones: true, masks: true },
    item: { camera_id: 'cam_z' },
  });
  for (let i = 0; i < 60; i++) painter.repaintAt(i / 30);
  assert.equal(count.draws, 1, 'zwei Sekunden Wiedergabe, eine Zeichnung');
  painter.setLayers({ zones: false });
  assert.equal(stage.layers.zones.firstElementChild, null, 'der Schalter leert die Ebene');
  state.cameras = [];
});
