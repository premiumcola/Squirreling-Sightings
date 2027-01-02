import test from 'node:test';
import assert from 'node:assert/strict';
import '../../library/_tests/_setup.js';

const { lightChipHTML, severityChipHTML } = await import('../_score-chip.js');
const { libraryCardHTML } = await import('../../library/_dispatch.js');

const sunItem = (light) => ({
  kind: 'sighting',
  id: 'sighting:s1',
  cam_id: 'cam1',
  start: '2026-12-31T16:20:00',
  extra: { sighting_id: 's1', event_type: 'sun_timelapse_set', light },
});

test('a golden sunset says so, with rating and length on tap', () => {
  const html = lightChipHTML({ level: 'golden', rating: 100, minutes: 14 });
  assert.match(html, /ws-score-chip--golden/);
  assert.match(html, /<\/svg>Golden</);
  assert.match(html, /data-score-tip="Goldene Stunde im Bild: 100 von 100 · etwa 14 min"/);
});

test('a plain sunset says there is no gold', () => {
  assert.match(lightChipHTML({ level: 'plain', rating: 0 }), /Kein Gold/);
});

test('an unrated or unreadable video makes no claim', () => {
  assert.equal(lightChipHTML(undefined), '');
  assert.equal(lightChipHTML({ level: 'unknown', rating: null }), '');
});

test('the type name can be hidden on a phone, where the badge is a round icon', () => {
  const html = libraryCardHTML(sunItem(null), {});
  assert.match(html, /<span class="mmc-tl-name">sunset<\/span>/);
});

test('storms keep their strength in percent', () => {
  assert.match(severityChipHTML(0.62), /62%/);
  assert.equal(severityChipHTML(undefined), '');
});

test('the rating travels from the library feed onto the card', () => {
  const html = libraryCardHTML(sunItem({ level: 'hint', rating: 30, minutes: 2 }), {});
  assert.match(html, /Etwas Gold/);
  assert.doesNotMatch(libraryCardHTML(sunItem(null), {}), /ws-score-chip/);
});
