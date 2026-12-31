// ─── live-update.js ────────────────────────────────────────────────────────
// Stage 6 of the legacy.js → ES modules refactor — the 3-second
// camera-status poll + the cross-domain loadAll() bootstrapper. Both
// orchestrate every other module by calling its exported render
// function; for renderers that still live in legacy.js we resolve via
// window.X (transitional — the bridge shrinks one stage at a time as
// each domain extracts).
import { state } from './core/state.js';
import { byId } from './core/dom.js';
import { j } from './core/api.js';
import {
  renderDashboard,
  showCameraReloadAnimation,
  startBgLuminanceMonitor,
  _refreshLivePillForCard,
  _resetFailedSnapshotIds,
} from './dashboard.js';
import { startPreviewRefresh } from './dashboard/preview-refresh.js';
import { renderTimeline } from './timeline.js';
import { _renderGlobalStatusRows } from './camedit/detection.js';
import { renderCameraSettings, hydrateSettings } from './camedit/index.js';
import { loadMediaStorageStats } from './chrome/storage-stats.js';
import { hydrateTelegram, initTelegramTabs } from './telegram.js';
import { hydratePushUI } from './push.js';
import { _renderAlertStatusStrip } from './alerting.js';

let _liveUpdateInterval = null;
let _liveTickBusy = false;
// A round still unanswered after this long is aborted. Without it one
// hung request would hold the busy flag forever and freeze every pill.
export const LIVE_TICK_TIMEOUT_MS = 10000;
const _prevCamStatuses = new Map();
// E4 · per-card tracking of the most recent flash timestamps per class.
// Detection identity is (camId, class, age_s) — a class re-flashes only
// when the backend's age_s value drops back below the threshold from
// a fresh event, which is the same heuristic recent_detections uses.
const _lastFlashedAge = new Map(); // camId → Map(label → lastSeenAge)

export function startLiveUpdate() {
  if (_liveUpdateInterval) clearInterval(_liveUpdateInterval);
  state.cameras.forEach((c) => _prevCamStatuses.set(c.id, c.status));
  _liveUpdateInterval = setInterval(_liveTick, 3000);
}

// One status round. Skipped while the tab is in the background — nobody
// sees the pills, yet a phone left on the dashboard kept the server
// assembling the full camera list every 3 s — and while the previous
// round is still out: on a slow link setInterval otherwise stacks
// requests whose answers land out of order.
export async function _liveTick() {
  if (document.hidden || _liveTickBusy) return;
  _liveTickBusy = true;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), LIVE_TICK_TIMEOUT_MS);
  try {
    const r = await j('/api/cameras', { signal: ctl.signal });
    let needsRedraw = false;
    (r.cameras || []).forEach((c) => {
      if (_applyStatusChange(c)) needsRedraw = true;
      // Always update live pill and FPS display
      const card = byId('cameraCards')?.querySelector(`[data-camid="${CSS.escape(c.id)}"]`);
      if (card) _applyCamToCard(card, c);
    });
    if (needsRedraw) {
      state.cameras = r.cameras || state.cameras;
      renderDashboard();
    }
    // Erkennung + Alerting status strips refresh on every tick.
    // Both are direct named imports since stages 8 + 17.
    _renderGlobalStatusRows();
    // The Alerting strip sits in static cam-edit markup and stays in
    // the DOM, display:none, unless that tab is open. Only then is its
    // /api/system/telegram round trip worth anything; opening the
    // editor hydrates it once on its own (camedit/edit-panel.js).
    if (byId('alertStatusStrip')?.getClientRects().length) _renderAlertStatusStrip();
  } catch {
    /* silent */
  } finally {
    clearTimeout(timer);
    _liveTickBusy = false;
  }
}

// Status transition bookkeeping for one camera. Returns true when the
// camera flipped between active and not-active, which needs a redraw.
function _applyStatusChange(c) {
  const prev = _prevCamStatuses.get(c.id);
  _prevCamStatuses.set(c.id, c.status);
  if (prev === c.status) return false;
  if (c.status === 'starting') showCameraReloadAnimation(c.id);
  // Camera settings list badge
  const item = byId('cameraSettingsList')?.querySelector(`[data-camid="${CSS.escape(c.id)}"]`);
  if (item) {
    const stCol = (s) => (s === 'active' ? 'good' : s === 'error' ? 'danger' : 'warn');
    const b = item.querySelector('.badge');
    if (b) {
      b.className = `badge ${stCol(c.status)}`;
      b.textContent = c.status || '—';
    }
  }
  return (prev === 'active') !== (c.status === 'active');
}

function _applyCamToCard(card, c) {
  const livePill = card.querySelector('.cv-pill-live-wrap');
  if (livePill) {
    const isActive = c.status === 'active';
    livePill.classList.toggle('cv-live-active', isActive);
    livePill.classList.toggle('cv-live-off', !isActive);
    // Renamed from .cv-live-exp-header during the ground-up
    // rewrite of the pill — see 03-dashboard.css for the new
    // structure. The inner span carrying "Livestream aktiv /
    // inaktiv" is the second span (after the dot) under the
    // detail header.
    const hdr = livePill.querySelector('.cv-live-detail-header span:last-child');
    if (hdr) hdr.textContent = 'Livestream ' + (isActive ? 'aktiv' : 'inaktiv');
    const cached = (state.cameras || []).find((x) => x.id === c.id);
    if (cached) {
      cached.preview_fps = c.preview_fps;
      cached.stream_mode = c.stream_mode;
      cached.preview_resolution = c.preview_resolution;
      cached.resolution = c.resolution;
      cached.status = c.status;
    }
    _refreshLivePillForCard(c.id);
  }
  // Object-icon red glow: each .cv-surveil-tgt whose data-cls
  // is in c.recent_detections (within the 10 s window the
  // backend filters to) gets .is-hot. Tgts whose class is
  // absent on this tick get .is-hot stripped. classList.toggle
  // with a boolean second arg is idempotent — the DOM only
  // mutates when the state actually flips, so steady-state
  // polls don't churn. Backend feeds this list only when an
  // event was finalised, so absence of glow during a walk-
  // through means no event ever fired (capture/motion/confirm
  // upstream of telegram).
  const recentSet = new Set((c.recent_detections || []).map((d) => d.label));
  card.querySelectorAll('.cv-surveil-tgt').forEach((tgt) => {
    const cls = tgt.dataset.cls;
    tgt.classList.toggle('is-hot', !!cls && recentSet.has(cls));
  });
  _flashFreshDetections(card, c);
}

// E4 · Detection-flash on the class-icon glyphs in the
// bottom-left cluster. Match recent_detections fresher
// than 2 s against the class pills (data-cls attribute) and
// re-arm the .cv-class-pill--flash animation on each new
// event. _lastFlashedAge protects against re-flashing the
// same detection on subsequent polls.
function _flashFreshDetections(card, c) {
  const detSeen = _lastFlashedAge.get(c.id) || new Map();
  (c.recent_detections || []).forEach((det) => {
    if (!det || !det.label || typeof det.age_s !== 'number') return;
    if (det.age_s >= 2) return;
    const prev = detSeen.get(det.label);
    if (prev != null && det.age_s >= prev) return;
    detSeen.set(det.label, det.age_s);
    const pill = card.querySelector(`.cv-class-pill[data-cls="${CSS.escape(det.label)}"]`);
    if (!pill) return;
    pill.style.setProperty('--flash-color', `var(--class-${det.label})`);
    pill.classList.remove('cv-class-pill--flash');
    void pill.offsetWidth;
    pill.classList.add('cv-class-pill--flash');
    setTimeout(() => pill.classList.remove('cv-class-pill--flash'), 720);
  });
  _lastFlashedAge.set(c.id, detSeen);
}

// Cross-domain bootstrap — fetch the bootstrap+config+cameras+timeline
// triad, then invoke every domain's render. Renderers from already-
// extracted modules import directly; renderers still in legacy.js
// route via window.X. Order matches the original byte-for-byte so
// shell-render → dashboard → timeline → settings-list → … ships in
// the same sequence.
export async function loadAll() {
  if (typeof window._restoreEditWrapper === 'function') window._restoreEditWrapper();
  // FÜNF ANFRAGEN, EIN RUNDLAUF. Sie hingen bis 2026-09-12 in einer
  // Kette aus `await`s hintereinander, obwohl keine von ihnen ein
  // Ergebnis der vorherigen braucht — am Handy also fünf volle
  // Laufzeiten, bevor überhaupt etwas gezeichnet wurde. Die Reihenfolge,
  // in der GEZEICHNET wird, bleibt unverändert; nur das Holen läuft
  // jetzt nebeneinander.
  const [bootstrap, config, cameras, timeline] = await Promise.all([
    j('/api/bootstrap'),
    j('/api/config'),
    j('/api/cameras'),
    j(
      `/api/timeline?hours=${state.tlHours || 168}${state.label ? `&label=${encodeURIComponent(state.label)}` : ''}`,
    ),
    loadMediaStorageStats(),
  ]);
  state.bootstrap = bootstrap;
  state.config = config;
  state.cameras = cameras.cameras || [];
  state.timeline = timeline;
  _resetFailedSnapshotIds();
  if (typeof window._updateMobileDockLiveDot === 'function') window._updateMobileDockLiveDot();
  renderDashboard();
  renderTimeline();
  renderCameraSettings();
  hydrateSettings();
  hydrateTelegram();
  initTelegramTabs();
  hydratePushUI();
  if (typeof window.initWeatherTabs === 'function') window.initWeatherTabs();
  if (typeof window.initWeatherStats === 'function') window.initWeatherStats();
  if (typeof window.loadWeatherSightings === 'function') await window.loadWeatherSightings();
  if (typeof window.hydrateWeatherSettings === 'function') window.hydrateWeatherSettings();
  if (typeof window.initLibraryPage === 'function') window.initLibraryPage();
  if (typeof window.loadTlStatus === 'function') window.loadTlStatus();
  if (typeof window._updateTlActiveTags === 'function')
    window._updateTlActiveTags(state.cameras || []);
  if (state.bootstrap.needs_wizard && typeof window.openWizard === 'function') window.openWizard();
  const wizBtn = byId('openWizardBtn');
  if (wizBtn)
    wizBtn.classList.toggle(
      'hidden',
      !!state.bootstrap?.wizard_completed || !state.bootstrap?.needs_wizard,
    );
  startPreviewRefresh();
  startBgLuminanceMonitor();
  if (typeof window.updateMediaSectionTitle === 'function') window.updateMediaSectionTitle();
}

// loadAll has many callsites in legacy.js (toggleArm, cam-edit save,
// quick-delete, etc.) — exposing on window keeps those callers
// resolving without a per-callsite import edit. Once those domains
// migrate they can switch to a named import.
window.loadAll = loadAll;
