"""Hold a number and slide it sideways instead of the browser's arrows.

„korrigier die chooser tag hoch runter auf moderner! evtl mit scrollen
oder zahl halten und einfach nach links rechts schiben" (Roman,
31.12.2026). The numbers decide when recordings expire, so what must NOT
change one matters as much as what does: a scroll past, a tap, a gesture
the browser takes over.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from ._node_js import JS_URI, NODE_AVAILABLE, NODE_MISSING_REASON, run_js

_WEB = Path(__file__).resolve().parents[1] / "web" / "static"
needs_node = pytest.mark.skipif(not NODE_AVAILABLE, reason=NODE_MISSING_REASON)

# Listeners are kept by name so a test can play a gesture through them.
_FIELD = """
const made = [];
const node = () => ({ on: {}, style: { setProperty() {} }, attrs: {}, removed: false,
  offsetWidth: 216, offsetHeight: 90,
  setAttribute() {}, append() {}, before() {}, setPointerCapture() {},
  addEventListener(k, f) { this.on[k] = f; }, remove() { this.removed = true; },
  querySelector: () => ({}) });
document.createElement = () => { const n = node(); made.push(n); return n; };
document.body = node();
window.innerWidth = 430;
const events = [];
const input = Object.assign(node(), { min: '1', max: '365', value: '60',
  dispatchEvent(e) { events.push(e.type + ':' + this.value); },
  getBoundingClientRect: () => ({ left: 300, top: 400, width: 84, bottom: 444 }),
  focus() { document.activeElement = this; }, blur() { document.activeElement = null; },
  select() {} });
const { attachScrubNumber } = await import(JS + '/core/scrub-number.js');
attachScrubNumber(input, () => 'Tage');
const [wrap, grip] = made;
const down = (x) => grip.on.pointerdown({ button: 0, isPrimary: true, pointerId: 1, clientX: x });
const move = (x) => grip.on.pointermove({ clientX: x });
const wheel = (deltaY) => { let held = false;
  wrap.on.wheel({ deltaY, deltaMode: 0, preventDefault() { held = true; } }); return held; };
"""


@needs_node
def test_sliding_changes_the_number_and_commits_once_on_release():
    out = run_js(
        _FIELD
        + """
        down(300); move(320); const right = input.value; move(280); const left = input.value;
        const bubble = made[2]; const open = !!bubble && !bubble.removed;
        grip.on.pointerup(); grip.on.click();
        console.log(JSON.stringify({ right, left, open, closed: bubble.removed,
          commits: events.filter((e) => e.startsWith('change')), focused: document.activeElement === input }));
        """
    )
    assert out == {
        "right": 64,
        "left": 56,
        "open": True,
        "closed": True,
        "commits": ["change:56"],
        "focused": False,
    }


@needs_node
def test_a_tap_opens_the_field_and_changes_nothing():
    out = run_js(
        _FIELD
        + """
        down(300); move(302); grip.on.pointerup(); grip.on.click();
        console.log(JSON.stringify({ value: input.value, events, focused: document.activeElement === input }));
        """
    )
    assert out == {"value": "60", "events": [], "focused": True}


@needs_node
def test_a_gesture_the_browser_takes_over_puts_the_number_back():
    out = run_js(
        _FIELD
        + """
        down(300); move(340); const during = input.value; grip.on.pointercancel();
        console.log(JSON.stringify({ during, after: input.value }));
        """
    )
    assert out == {"during": 68, "after": "60"}


@needs_node
def test_the_wheel_only_counts_in_an_opened_field():
    out = run_js(
        _FIELD
        + """
        const passedOver = [wheel(-100), input.value];
        input.focus(); wheel(-100); const up = input.value; wheel(120); wheel(120);
        console.log(JSON.stringify({ passedOver, up, down: input.value }));
        """
    )
    assert out == {"passedOver": [False, "60"], "up": 61, "down": 59}


@needs_node
def test_the_scale_ends_at_its_limits_and_turns_back_at_once():
    out = run_js(
        _FIELD
        + """
        down(300); move(-100); const low = input.value; move(-90); const back = input.value;
        move(900); const high = input.value;
        console.log(JSON.stringify({ low, back, high }));
        """
    )
    assert out == {"low": 1, "back": 3, "high": 365}


@needs_node
def test_the_drag_is_fine_near_the_grip_and_reaches_a_year_on_a_phone():
    out = run_js(
        f"""
        const {{ unitsForDrag: u }} = await import('{JS_URI}/core/scrub-number.js');
        const all = Array.from({{ length: 330 }}, (_, x) => u(x));
        console.log(JSON.stringify({{ near: [u(5), u(10), u(-10)], far: u(300),
          steady: all.every((v, i) => !i || v >= all[i - 1]), mirrored: all.every((v, i) => u(-i) === 0 - v) }}));
        """
    )
    assert out["near"] == [1, 2, -2]
    assert out["far"] >= 305
    assert out["steady"] and out["mirrored"]


def test_the_page_still_scrolls_under_the_finger():
    css = (_WEB / "css" / "34b-number-scrub.css").read_text(encoding="utf-8")
    assert re.search(r"\.num-scrub-grip \{[^}]*touch-action:\s*pan-y", css, re.DOTALL)
    assert "::-webkit-inner-spin-button" in css, "the browser's arrows are back"


def test_the_panel_uses_it_and_the_stylesheet_ships():
    from app.css_builder import LOAD_ORDER

    assert "34b-number-scrub.css" in LOAD_ORDER
    js = (_WEB / "js" / "maintenance" / "index.js").read_text(encoding="utf-8")
    assert "attachScrubNumber(input" in js
