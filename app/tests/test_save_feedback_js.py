"""The save button answers — after the server, never before.

„wenn ich auf speichern drücke gibt es keine rückmeldung evtl kurz den
button grün aufblinken oder so??" (Roman, 31.12.2026). Green only once
the request succeeded, red when it failed, and the reason in words.
"""

from __future__ import annotations

import pytest

from ._node_js import JS_URI, NODE_AVAILABLE, NODE_MISSING_REASON, run_js

pytestmark = pytest.mark.skipif(not NODE_AVAILABLE, reason=NODE_MISSING_REASON)

_BUTTON = """
const classes = new Set();
const label = { nodeType: 3, textContent: 'Speichern' };
const btn = {
  childNodes: [{ nodeType: 1, textContent: '' }, label],
  classList: { add: (c) => classes.add(c), remove: (...cs) => cs.forEach((c) => classes.delete(c)) },
  dataset: {}, disabled: false, attrs: {},
  setAttribute(k, v) { this.attrs[k] = v; }, removeAttribute(k) { delete this.attrs[k]; },
};
"""


def test_gruen_erst_nach_der_antwort_des_servers():
    out = run_js(
        f"""
        const {{ withSaveFeedback }} = await import('{JS_URI}/core/save-feedback.js');
        {_BUTTON}
        let release;
        const pending = withSaveFeedback(btn, () => new Promise((r) => (release = r)));
        const during = {{ busy: btn.attrs['aria-busy'], disabled: btn.disabled,
                         green: classes.has('is-saved'), text: label.textContent }};
        release({{ ok: true }});
        await pending;
        console.log(JSON.stringify({{ during, green: classes.has('is-saved'),
          text: label.textContent, disabled: btn.disabled }}));
        """
    )
    assert out["during"] == {"busy": "true", "disabled": True, "green": False, "text": "Speichern"}
    assert out["green"] and out["text"] == "Gespeichert" and not out["disabled"]


def test_rot_mit_grund_wenn_es_scheitert():
    out = run_js(
        f"""
        const m = await import('{JS_URI}/core/save-feedback.js');
        {_BUTTON}
        let reason = '';
        try {{
          await m.withSaveFeedback(btn, async () => {{
            throw new Error(JSON.stringify({{ error: 'retention_days: zu groß' }}));
          }});
        }} catch (err) {{ reason = m.saveErrorReason(err); }}
        console.log(JSON.stringify({{ red: classes.has('is-failed'), green: classes.has('is-saved'),
          text: label.textContent, reason, offline: m.saveErrorReason(new TypeError('x')) }}));
        """
    )
    assert out["red"] and not out["green"]
    assert out["text"] == "Nicht gespeichert"
    assert out["reason"] == "retention_days: zu groß"
    assert out["offline"] == "Server nicht erreichbar"
