// ─── vplayer/_tests/stage-release.test.js ──────────────────────────────────
// Schließen gibt den Clip frei — nicht nur das Attribut.
//
// Der Defekt: die Bühne hat beim Abbau `pause()` und
// `removeAttribute('src')` gerufen und es dabei belassen. Das Entfernen
// des Attributs startet den Ladealgorithmus des Medienelements nicht;
// der Download lief weiter und der Decoder hielt seine Puffer, bis der
// Garbage Collector das Element irgendwann einsammelte. Erst `load()`
// auf dem quellenlosen Element bricht den Abruf ab.

import { test } from 'node:test';
import assert from 'node:assert/strict';

/** Ein Element, das jeden Aufruf in ein gemeinsames Protokoll schreibt. */
function _el(tag, log) {
  const attrs = {};
  return {
    tagName: tag.toUpperCase(),
    className: '',
    hidden: false,
    dataset: {},
    style: {},
    children: [],
    setAttribute: (k, v) => {
      attrs[k] = v;
    },
    getAttribute: (k) => attrs[k] ?? null,
    removeAttribute(k) {
      log.push(`${tag}.removeAttribute(${k})`);
      delete attrs[k];
    },
    addEventListener: () => {},
    removeEventListener: () => {},
    appendChild(c) {
      this.children.push(c);
      return c;
    },
    pause: () => log.push(`${tag}.pause()`),
    load: () => log.push(`${tag}.load()`),
  };
}

function _frame(log) {
  globalThis.document = { createElement: (tag) => _el(tag, log) };
  return {
    children: [],
    parentElement: null,
    innerHTML: '',
    appendChild(c) {
      this.children.push(c);
      return c;
    },
    getBoundingClientRect: () => ({ width: 800, height: 450 }),
  };
}

const { mountStage } = await import('../_stage.js');

test('der Abbau bricht den Clip-Download ab: pause, src weg, dann load()', () => {
  const log = [];
  const stage = mountStage(_frame(log), { mode: 'recorded' });
  stage.video.setAttribute('src', '/media/clip.mp4');
  stage.teardown();

  const pause = log.indexOf('video.pause()');
  const drop = log.indexOf('video.removeAttribute(src)');
  const load = log.indexOf('video.load()');
  assert.ok(pause >= 0, 'pause() fehlt');
  assert.ok(drop > pause, 'src muss nach pause() weg');
  assert.ok(
    load > drop,
    'load() muss NACH dem Entfernen von src kommen — sonst lädt es den Clip neu',
  );
  assert.equal(stage.video.getAttribute('src'), null);
});

test('auch die Live-Bühne gibt ihr Bild frei', () => {
  const log = [];
  const stage = mountStage(_frame(log), { mode: 'live' });
  stage.img.setAttribute('src', 'blob:snapshot');
  stage.teardown();
  assert.ok(log.includes('img.removeAttribute(src)'));
  assert.equal(stage.img.getAttribute('src'), null);
});

test('ein Element ohne load() (alter WebKit-Stub) bricht den Abbau nicht', () => {
  const log = [];
  const stage = mountStage(_frame(log), { mode: 'recorded' });
  stage.video.load = () => {
    throw new Error('InvalidStateError');
  };
  assert.doesNotThrow(() => stage.teardown());
  assert.ok(log.includes('img.removeAttribute(src)'), 'das Bild muss trotzdem freigegeben werden');
});
