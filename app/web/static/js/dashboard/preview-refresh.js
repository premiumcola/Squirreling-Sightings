// ─── dashboard/preview-refresh.js ──────────────────────────────────────────
// The 5 fps preview loop behind the camera tiles, carved out of
// dashboard.js. Every 200 ms an eligible tile's <img> gets its src
// timestamp bumped and the browser fetches a fresh snapshot.jpg — one
// full JPEG encode on the server per request. A tile is eligible only
// when all of this holds:
//
//   · the tab is in the foreground;
//   · the tile is on screen. The dashboard stays in the DOM while the
//     user scrolls through Mediathek, Statistik or Einstellungen, and
//     every tile kept costing five encodes a second down there;
//   · its previous frame has arrived. Bumping src while a request is
//     still in flight cancels it in the browser but not on the server,
//     so on a link slower than 200 ms every tick burned an encode and
//     not one frame ever painted — a frozen tile at full server load;
//   · it is not an HD tile (the MJPEG stream refreshes itself) and its
//     id is not marked dead (post-rename 404 storm, snapshot-poll.js).
import { byId } from '../core/dom.js';
import { _camIdFromImg, _isSnapshotIdDead, _markSnapshotSent } from './snapshot-poll.js';

export const PREVIEW_REFRESH_MS = 200;
// A request older than this counts as lost and is re-issued, so one
// dropped response can never stall a tile for good. Longer than the
// 3 s retry cap in _camImgRetry, which owns the img while it backs off.
export const PREVIEW_STALE_MS = 5000;

const _offScreen = new WeakSet();
let _tracked = [];
let _io = null;
let _interval = null;

function _observer() {
  if (_io || typeof IntersectionObserver === 'undefined') return _io;
  _io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (e.isIntersecting) _offScreen.delete(e.target);
      else _offScreen.add(e.target);
    }
  });
  return _io;
}

// Observe tiles the last renderDashboard created, drop the ones it
// replaced. A tile is treated as on screen until the observer's first
// report — a fresh grid must never start out frozen.
function _syncObserved(imgs) {
  const io = _observer();
  if (!io) return;
  _tracked = _tracked.filter((img) => {
    if (img.isConnected) return true;
    io.unobserve(img);
    return false;
  });
  for (const img of imgs) {
    if (_tracked.includes(img)) continue;
    _tracked.push(img);
    io.observe(img);
  }
}

export function _isPreviewDue(img, now = Date.now()) {
  if (img.dataset.hdMode === '1') return false;
  if (_offScreen.has(img)) return false;
  if (_isSnapshotIdDead(_camIdFromImg(img))) return false;
  const sent = Number(img.dataset.snapSent || 0);
  return !sent || now - sent >= PREVIEW_STALE_MS;
}

export function _previewTick() {
  if (document.hidden) return;
  const grid = byId('cameraCards');
  if (!grid) return;
  const imgs = Array.from(grid.querySelectorAll('.cv-img.loaded'));
  _syncObserved(imgs);
  const now = Date.now();
  for (const img of imgs) {
    if (!_isPreviewDue(img, now)) continue;
    _markSnapshotSent(img, now);
    img.src = img.src.split('?')[0] + '?t=' + now;
  }
}

export function startPreviewRefresh() {
  if (_interval) clearInterval(_interval);
  _interval = setInterval(_previewTick, PREVIEW_REFRESH_MS);
}
