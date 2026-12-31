// ─── vplayer/_overlay-zones.js ─────────────────────────────────────────────
// The zone / mask canvas of the player's overlay — split out of
// _overlay-paint.js, which was at its line budget, because this is the
// one layer that does NOT change from frame to frame.
//
// It is painted on the same call as the boxes, and the boxes repaint on
// every animation frame while a clip plays (vplayer/index.js's playhead
// loop → repaintAt) and on every live tick. The polygons do not: they
// are the camera's, fixed for the whole mount, and their picture only
// moves when the picture rect, the device pixel ratio, the source size
// or a zone / mask switch does. Resizing a canvas clears it and
// reallocates its backing store, so redrawing it unchanged ~60 times a
// second was pure waste — and reading the host's box for it right after
// the box layer's innerHTML write forced a synchronous layout per frame.
//
// So the canvas remembers what it was last drawn for, and an unchanged
// key leaves it alone. The size comes from the stage's own picture rect,
// which is exactly the box _stage.js pinned this host to.

import { renderZoneLayer } from '../mediaview/canvas/zone-layer.js';

/** canvas → the key it was last drawn for. A wiped host drops both. */
const _drawnFor = new WeakMap();

/**
 * Paint the polygons into a canvas sized to the layer host.
 *
 * The host is already the picture rect, so the fit rect renderZoneLayer
 * clips to is the whole canvas — see _overlay-paint.js's header.
 *
 * @param {HTMLElement} host  the stage's `zones` layer
 * @param {{zones:Array, masks:Array}} polys  the camera's polygons
 * @param {{w:number, h:number}|null} src     source pixel size
 * @param {object} on   layer switches; only `zones` and `masks` are read
 * @param {{w:number, h:number}} box  picture rect = the host's size
 */
export function paintZones(host, polys, src, on, box) {
  if (!host) return;
  const show = { zones: on.zones ? polys.zones : [], masks: on.masks ? polys.masks : [] };
  if (!src || !(box.w > 0) || !(box.h > 0) || (!show.zones.length && !show.masks.length)) {
    if (host.firstChild) host.innerHTML = '';
    return;
  }
  const dpr = window.devicePixelRatio || 1;
  const key = `${box.w}x${box.h}@${dpr}|${src.w}x${src.h}|${show.zones.length}|${show.masks.length}`;
  let cv = host.firstElementChild;
  if (cv && _drawnFor.get(cv) === key) return;
  if (!cv) {
    cv = document.createElement('canvas');
    host.appendChild(cv);
  }
  cv.width = Math.round(box.w * dpr);
  cv.height = Math.round(box.h * dpr);
  const ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  renderZoneLayer(cv, show, src.w, src.h, {}, { x: 0, y: 0, w: box.w, h: box.h });
  _drawnFor.set(cv, key);
}
