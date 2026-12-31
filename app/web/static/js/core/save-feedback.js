// Save feedback on the button itself — after the server answered.
//
// The Mediathek-Verwaltung confirmed a save with a 12 px grey word beside
// the button and a toast at the screen edge; on the phone neither was
// where the thumb was: „wenn ich auf speichern drücke gibt es keine
// rückmeldung evtl kurz den button grün aufblinken oder so??". The
// button that was pressed now answers: busy while the request runs, green
// „Gespeichert" on success, red „Nicht gespeichert" on failure. Never
// before the response — a green flash for a request that then fails would
// be worse than none.

const LABELS = { 'is-saved': 'Gespeichert', 'is-failed': 'Nicht gespeichert' };
const HOLD_MS = { 'is-saved': 2000, 'is-failed': 4000 };
const timers = new WeakMap();

// The button's visible word: its last non-blank text node, so an icon
// before it stays untouched.
function _labelNode(btn) {
  const texts = [...btn.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim());
  return texts[texts.length - 1] || null;
}

function _show(btn, label, state, idle) {
  btn.classList.add(state);
  if (label) label.textContent = LABELS[state];
  timers.set(
    btn,
    setTimeout(() => {
      btn.classList.remove(state);
      if (label) label.textContent = idle;
    }, HOLD_MS[state]),
  );
}

/** Run `task` (an async save) and let `btn` report how it ended.
 *  Rethrows a failure so the caller can still show the reason. */
export async function withSaveFeedback(btn, task) {
  if (!btn) return task();
  const label = _labelNode(btn);
  clearTimeout(timers.get(btn));
  btn.classList.remove('is-saved', 'is-failed');
  if (label && !btn.dataset.idleLabel) btn.dataset.idleLabel = label.textContent;
  const idle = btn.dataset.idleLabel || '';
  if (label) label.textContent = idle;
  btn.disabled = true;
  btn.setAttribute('aria-busy', 'true');
  try {
    const result = await task();
    _show(btn, label, 'is-saved', idle);
    return result;
  } catch (err) {
    _show(btn, label, 'is-failed', idle);
    throw err;
  } finally {
    btn.disabled = false;
    btn.removeAttribute('aria-busy');
  }
}

/** A failed save's reason in words: the server's `{"error": …}` text
 *  rather than the raw JSON body, „Server nicht erreichbar" when the
 *  request never landed. */
export function saveErrorReason(err) {
  if (err instanceof TypeError) return 'Server nicht erreichbar';
  const text = (err && err.message) || String(err);
  try {
    return JSON.parse(text).error || text;
  } catch {
    return text;
  }
}
