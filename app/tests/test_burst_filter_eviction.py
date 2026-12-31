"""BurstRateLimitFilter forgets keys that went quiet.

Every WARNING template got a ``_state`` entry that was never removed,
and the sweeper walks the whole dict once a second under the lock that
every WARNING call also takes. The unhealthy ``[heartbeat]`` line is
pre-formatted (its uptime changes each time), so a five-minute cadence
added 288 never-freed keys a day while Telegram was down.

Pinned here: suppression and the "[…repeated K×]" tail behave as
before; a key whose window closed with nothing outstanding is dropped,
and its next record passes exactly like the first of a fresh burst.
"""

from __future__ import annotations

import logging
import types

import pytest

from app import logging_setup as mod


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(
        mod, "time", types.SimpleNamespace(time=lambda: now[0], sleep=lambda s: None)
    )
    return now


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.msgs: list[str] = []

    def emit(self, record):
        self.msgs.append(record.getMessage())


def _rec(msg: str) -> logging.LogRecord:
    return logging.LogRecord("app.app.test", logging.WARNING, "", 0, msg, None, None)


def _filter_with_capture():
    f = mod.BurstRateLimitFilter(burst_n=3, window_s=30.0)
    cap = _Capture()
    f._summary_targets = [cap]
    return f, cap


def test_quiet_unique_keys_are_dropped(clock):
    f, cap = _filter_with_capture()
    for i in range(50):
        assert f.filter(_rec("[heartbeat] uptime=%dm tg=error" % i))
    assert len(f._state) == 50
    clock[0] += 31
    f._sweep_once(clock[0])
    assert f._state == {}
    assert cap.msgs == []


def test_open_window_is_kept_and_keeps_suppressing(clock):
    f, _cap = _filter_with_capture()
    assert [f.filter(_rec("[mqtt] down")) for _ in range(3)] == [True] * 3
    clock[0] += 10
    f._sweep_once(clock[0])
    assert len(f._state) == 1
    assert f.filter(_rec("[mqtt] down")) is False


def test_suppressed_tail_is_summarised_then_key_dropped(clock):
    f, cap = _filter_with_capture()
    results = [f.filter(_rec("[tg] conflict")) for _ in range(5)]
    assert results == [True, True, True, False, False]
    clock[0] += 31
    f._sweep_once(clock[0])
    assert cap.msgs == ["[…repeated 2× in last 30s] [tg] conflict"]
    assert len(f._state) == 1
    clock[0] += 31
    f._sweep_once(clock[0])
    assert f._state == {}
    assert [f.filter(_rec("[tg] conflict")) for _ in range(4)] == [True, True, True, False]
