// ─── weather/_score-chip.js ─────────────────────────────────────────────
// The small chip under a weather card's type badge. Tapping it opens a
// toast with `data-score-tip` (library/_bind.js), because title= never
// shows on a touch screen.
import { esc } from '../core/dom.js';

function _chipHTML({ body, tip, label, mod = '' }) {
  return `<span class="ws-score-chip${mod}" role="button" tabindex="0" style="pointer-events:auto" title="${esc(tip)}" aria-label="${esc(label)}, ${esc(tip)}" data-score-tip="${esc(tip)}">${body}</span>`;
}

// How strong a storm, snowfall or fog was, in percent.
export function severityChipHTML(score) {
  const pct = Math.round((score || 0) * 100);
  if (pct <= 0) return '';
  return _chipHTML({
    body: `${pct}%<span class="ws-score-info" aria-hidden="true">ⓘ</span>`,
    tip: 'Stärke des Wetterereignisses',
    label: `${pct} Prozent`,
  });
}

const _SUN =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M7 17a5 5 0 0 1 10 0"/><path d="M12 8V5M5.6 10.6 3.8 8.8M18.4 10.6l1.8-1.8M2 17h20"/></svg>';

const _LIGHT_LABEL = {
  golden: 'Golden',
  hint: 'Etwas Gold',
  plain: 'Kein Gold',
};

// Is golden light to be seen in a sunrise or sunset video? `light` comes
// from weather_service/_sun_light.py. Nothing for a video that has not
// been rated yet or could not be read — „Kein Gold“ would be a claim.
export function lightChipHTML(light) {
  const label = light && _LIGHT_LABEL[light.level];
  if (!label) return '';
  const minutes = light.minutes ? ` · etwa ${light.minutes} min` : '';
  return _chipHTML({
    body: `${_SUN}${label}`,
    tip: `Goldene Stunde im Bild: ${light.rating} von 100${minutes}`,
    label,
    mod: ` ws-score-chip--${light.level}`,
  });
}
