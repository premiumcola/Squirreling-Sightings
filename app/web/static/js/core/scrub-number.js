// ─── core/scrub-number.js ──────────────────────────────────────────────────
// A number you hold and slide sideways, instead of the browser's tiny
// up/down arrows. The ruler shows only while the number is held; a plain
// tap still opens the field for typing, and once it is open the mouse
// wheel steps it.
//
// The press lands on a transparent grip over the input, not on the input
// itself. On iOS a held text field answers with its own magnifier, and
// `user-select: none` on an <input> stops Safari from accepting keys.
//
// The wheel counts only in a field the operator opened: these numbers
// decide when recordings expire, and scrolling past must not change one.

const SLOP_PX = 4;
const HOLD_MS = 140;
const STEP_PX = 5;
const FINE_PX = 40;
const NOTCH_PX = 50;
const EDGE_PX = 8;

export function clampedValue(input, value = input.value) {
  const min = Number(input.min);
  const max = Number(input.max);
  const v = value === '' ? NaN : Math.round(Number(value));
  return Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : min;
}

// One unit per STEP_PX near the grip, then quadratically faster, so a
// phone's width reaches from 60 to 365 and single days stay hittable.
export function unitsForDrag(dx) {
  const d = Math.abs(dx);
  const far = Math.max(0, d - FINE_PX);
  const units = Math.trunc(d / STEP_PX + (far * far) / 200);
  return dx < 0 ? 0 - units : units;
}

// A mouse notch is one step whatever its pixel size; a trackpad's small
// deltas add up first. Up counts up.
export function wheelStep(ev, carry = 0) {
  const dy = ev.deltaMode ? ev.deltaY * NOTCH_PX : ev.deltaY;
  const sum = Math.abs(dy) >= NOTCH_PX ? dy : carry + dy;
  return Math.abs(sum) >= NOTCH_PX ? { step: sum > 0 ? -1 : 1, carry: 0 } : { step: 0, carry: sum };
}

function _openBubble(input) {
  const el = document.createElement('div');
  el.className = 'num-scrub-bubble';
  el.setAttribute('aria-hidden', 'true');
  el.innerHTML =
    '<span class="num-scrub-read"><b></b><span></span></span>' +
    '<span class="num-scrub-ruler"><i></i></span>';
  el.style.setProperty('--min', input.min);
  el.style.setProperty('--span', Number(input.max) - Number(input.min));
  document.body.append(el);
  const at = input.getBoundingClientRect();
  const left = at.left + at.width / 2 - el.offsetWidth / 2;
  const above = at.top - el.offsetHeight - EDGE_PX;
  el.style.left = `${Math.max(EDGE_PX, Math.min(left, window.innerWidth - el.offsetWidth - EDGE_PX))}px`;
  el.style.top = `${above >= EDGE_PX ? above : at.bottom + EDGE_PX}px`;
  return el;
}

function _paintBubble(el, input, unitText) {
  const value = clampedValue(input);
  el.style.setProperty('--at', value - Number(input.min));
  el.querySelector('b').textContent = value;
  el.querySelector('.num-scrub-read span').textContent = unitText();
}

function _write(input, value) {
  if (String(value) === input.value) return;
  input.value = value;
  input.dispatchEvent(new Event('input', { bubbles: true }));
}

const _commit = (input) => input.dispatchEvent(new Event('change', { bubbles: true }));

function _bindPress(grip, input, unitText) {
  let press = null;
  let scrubbed = false;
  const show = () => {
    press.bubble ||= _openBubble(input);
    _paintBubble(press.bubble, input, unitText);
  };
  const end = () => {
    const done = press;
    press = null;
    clearTimeout(done?.timer);
    done?.bubble?.remove();
    return done;
  };
  grip.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0 || !ev.isPrimary) return;
    end();
    scrubbed = false;
    grip.setPointerCapture?.(ev.pointerId);
    press = { x: ev.clientX, base: clampedValue(input), before: input.value };
    press.timer = setTimeout(show, HOLD_MS);
  });
  grip.addEventListener('pointermove', (ev) => {
    if (!press) return;
    const dx = ev.clientX - press.x;
    if (!scrubbed && Math.abs(dx) < SLOP_PX) return;
    if (!scrubbed && document.activeElement === input) input.blur();
    scrubbed = true;
    const wanted = press.base + unitsForDrag(dx);
    const value = clampedValue(input, wanted);
    // At the end of the scale the grip moves along, so turning back
    // answers at once instead of first undoing the overshoot.
    if (value !== wanted) Object.assign(press, { x: ev.clientX, base: value });
    _write(input, value);
    show();
  });
  grip.addEventListener('pointerup', () => {
    if (end() && scrubbed) _commit(input);
  });
  // The browser took the gesture over (the finger scrolls the page).
  grip.addEventListener('pointercancel', () => {
    const done = end();
    if (!done || !scrubbed) return;
    _write(input, done.before);
    _commit(input);
  });
  grip.addEventListener('contextmenu', (ev) => press && ev.preventDefault());
  grip.addEventListener('click', () => {
    if (scrubbed) return;
    input.focus();
    input.select();
  });
}

function _bindWheel(wrap, input) {
  let carry = 0;
  wrap.addEventListener(
    'wheel',
    (ev) => {
      if (document.activeElement !== input || ev.ctrlKey) return;
      ev.preventDefault();
      const turn = wheelStep(ev, carry);
      carry = turn.carry;
      if (turn.step) _write(input, clampedValue(input, clampedValue(input) + turn.step));
    },
    { passive: false },
  );
}

// `unitText` is read after every step, so a row that renames its unit
// ("0 = nie löschen") says the same thing in the bubble.
export function attachScrubNumber(input, unitText = () => '') {
  const wrap = document.createElement('span');
  wrap.className = 'num-scrub';
  const grip = document.createElement('span');
  grip.className = 'num-scrub-grip';
  grip.setAttribute('aria-hidden', 'true');
  input.before(wrap);
  wrap.append(input, grip);
  _bindPress(grip, input, unitText);
  _bindWheel(wrap, input);
}
