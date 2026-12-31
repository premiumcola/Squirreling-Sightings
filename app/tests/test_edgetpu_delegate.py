"""The EdgeTPU-delegate warning must name the error that actually happened.

The helper used to try all three platform filenames in turn and log the
last failure. On Linux that was always "edgetpu.dll: cannot open shared
object file" — so when the 2026-12-31 Coral outage made libedgetpu.so.1
fail with "Failed to load delegate", the log pointed at a missing Windows
library instead. Only the current platform's name is tried now, and its
error is the one reported.
"""

from __future__ import annotations

import logging
import sys
import types

import pytest

from app.detectors import _edgetpu

MODEL = "/app/models/coco_ssd_mobilenet_v2_coco_quant_postprocess_edgetpu.tflite"


@pytest.fixture
def fake_tflite(monkeypatch):
    """Stub tflite_runtime.interpreter whose load_delegate always fails."""
    calls: list[str] = []

    def load_delegate(lib, options=None):
        calls.append(lib)
        raise ValueError(f"Failed to load delegate from {lib}")

    interpreter = types.ModuleType("tflite_runtime.interpreter")
    interpreter.load_delegate = load_delegate
    package = types.ModuleType("tflite_runtime")
    package.interpreter = interpreter
    monkeypatch.setitem(sys.modules, "tflite_runtime", package)
    monkeypatch.setitem(sys.modules, "tflite_runtime.interpreter", interpreter)
    return calls


@pytest.mark.parametrize(
    ("system", "lib"),
    [("Linux", "libedgetpu.so.1"), ("Darwin", "libedgetpu.1.dylib"), ("Windows", "edgetpu.dll")],
)
def test_tries_only_the_platform_library(monkeypatch, fake_tflite, system, lib):
    monkeypatch.setattr(_edgetpu.platform, "system", lambda: system)

    assert _edgetpu.make_delegate_interpreter(MODEL) is None
    assert fake_tflite == [lib]


def test_unknown_platform_falls_back_to_linux_name(monkeypatch):
    monkeypatch.setattr(_edgetpu.platform, "system", lambda: "FreeBSD")

    assert _edgetpu.delegate_lib_name() == "libedgetpu.so.1"


def test_warning_carries_the_real_linux_error(monkeypatch, fake_tflite, caplog):
    monkeypatch.setattr(_edgetpu.platform, "system", lambda: "Linux")

    with caplog.at_level(logging.WARNING, logger=_edgetpu.log.name):
        _edgetpu.make_delegate_interpreter(MODEL)

    text = caplog.text
    assert "Failed to load delegate from libedgetpu.so.1" in text
    assert "edgetpu.dll" not in text
