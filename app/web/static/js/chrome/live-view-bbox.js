// ─── chrome/live-view-bbox.js ──────────────────────────────────────────────
// vm625 · bbox overlay of the desktop Live modal, carved out of
// live-view.js. live-view.js polls the detection endpoint and hands
// each answer to _renderLvBboxOverlay, which paints the PASS-verdict
// boxes onto an SVG laid exactly over the on-screen media pixels.
import { byId } from '../core/dom.js';
import { colors } from '../core/icons.js';
import { fittedRect } from '../core/video-fit.js';

function _ensureLvBboxOverlay() {
  let svg = byId('liveViewBboxOverlay');
  if (svg) return svg;
  const wrap = byId('liveViewWrap');
  if (!wrap) return null;
  svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.id = 'liveViewBboxOverlay';
  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  svg.style.cssText =
    'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';
  wrap.appendChild(svg);
  return svg;
}

function _activeLvMediaEl() {
  // Whichever of <video> / <img> is currently visible drives the
  // fittedRect math — the SVG must sit over the on-screen pixels,
  // not the wrap's outer box.
  const video = byId('liveViewVideo');
  const img = byId('liveViewImg');
  if (video && video.style.display !== 'none' && video.videoWidth > 0) return video;
  if (img && img.style.display !== 'none') return img;
  return null;
}

function _positionLvOverlay(svg) {
  const wrap = byId('liveViewWrap');
  const mediaEl = _activeLvMediaEl();
  if (!wrap || !mediaEl || !svg) return;
  const wrapBox = wrap.getBoundingClientRect();
  const mBox = mediaEl.getBoundingClientRect();
  if (wrapBox.width <= 0 || mBox.width <= 0) return;
  const fit = fittedRect(mediaEl);
  const dx = mBox.left - wrapBox.left + fit.x;
  const dy = mBox.top - wrapBox.top + fit.y;
  svg.style.left = `${dx}px`;
  svg.style.top = `${dy}px`;
  svg.style.width = `${fit.w}px`;
  svg.style.height = `${fit.h}px`;
  svg.style.right = 'auto';
  svg.style.bottom = 'auto';
  svg.style.inset = 'auto';
}

export function _renderLvBboxOverlay(data) {
  const svg = _ensureLvBboxOverlay();
  if (!svg) return;
  _positionLvOverlay(svg);
  const fs = (data && data.frame_size) || { w: 1920, h: 1080 };
  svg.setAttribute('viewBox', `0 0 ${fs.w} ${fs.h}`);
  const dets = (data && data.detections) || [];
  // Only paint PASS verdicts in the regular Live modal — the user
  // wants the same picture they get in normal operation, not the
  // raw coral firehose (that's what the Simulieren mode is for).
  const passes = dets.filter((d) => d.verdict === 'pass');
  svg.innerHTML = passes
    .map((d) => {
      const c = colors[d.label] || '#cbd5e1';
      const [x, y, w, h] = d.bbox;
      const pct = Math.round((d.score || 0) * 100);
      const label = `${d.label} · ${pct}%`;
      return `<g>
      <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="none" stroke="${c}" stroke-width="3" vector-effect="non-scaling-stroke"/>
      <text x="${x + 4}" y="${y + 18}" fill="${c}" font-size="14" font-family="system-ui, sans-serif" font-weight="700" paint-order="stroke" stroke="rgba(0,0,0,0.7)" stroke-width="3">${label}</text>
    </g>`;
    })
    .join('');
}
