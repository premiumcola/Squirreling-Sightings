"""The detector's model input must not change when its prep gets cheaper.

`letterbox_rgb` swaps BGR→RGB on the ~300 px canvas instead of on the
full camera frame. That is only a performance change if the tensor is
bit-identical to the old order (swap the frame, then letterbox), so these
tests compare against that old order directly — for down- and upscaling,
odd sizes and both aspect directions — and check that the CPU tier
really hands the interpreter that tensor.
"""

from __future__ import annotations

import sys
import types

import cv2
import numpy as np
import pytest

from app.detectors._preprocess import letterbox, letterbox_rgb
from app.detectors.coral_object import CoralObjectDetector


def _old_order(frame, w, h):
    return letterbox(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), w, h)


@pytest.mark.parametrize(
    "shape",
    [(1440, 2560), (1080, 1920), (479, 641), (60, 100), (1920, 1080), (300, 300)],
)
def test_letterbox_rgb_is_bit_identical_to_converting_the_full_frame(shape):
    rng = np.random.default_rng(sum(shape))
    frame = rng.integers(0, 256, (*shape, 3), dtype=np.uint8)
    canvas, scale, pad_x, pad_y = letterbox_rgb(frame, 300, 300)
    ref, ref_scale, ref_px, ref_py = _old_order(frame, 300, 300)
    assert (scale, pad_x, pad_y) == (ref_scale, ref_px, ref_py)
    assert canvas.dtype == ref.dtype
    assert canvas.flags["C_CONTIGUOUS"]
    assert np.array_equal(canvas, ref)


def test_letterbox_rgb_really_swaps_the_channels():
    frame = np.zeros((90, 160, 3), dtype=np.uint8)
    frame[..., 0] = 200  # pure blue in BGR
    canvas, _s, _px, pad_y = letterbox_rgb(frame, 300, 300)
    centre = canvas[150, 150]
    assert tuple(int(v) for v in centre) == (0, 0, 200)
    assert tuple(int(v) for v in canvas[0, 0]) == (114, 114, 114)
    assert pad_y > 0


class _CapturingInterpreter:
    def __init__(self, **_kw):
        self.fed = None

    def allocate_tensors(self):
        return None

    def get_input_details(self):
        return [{"shape": np.array([1, 300, 300, 3]), "index": 0, "dtype": np.uint8}]

    def get_output_details(self):
        return [{"index": i, "dtype": np.float32} for i in range(1, 5)]

    def set_tensor(self, index, value):
        self.fed = np.array(value, copy=True)

    def invoke(self):
        return None

    def get_tensor(self, index):
        if index == 1:
            return np.zeros((1, 5, 4), dtype=np.float32)
        return np.zeros((1, 5), dtype=np.float32)


@pytest.fixture
def cpu_detector(monkeypatch):
    interp_mod = types.ModuleType("tflite_runtime.interpreter")

    def _no_delegate(lib, options=None):
        raise OSError("no Edge TPU in the test")

    interp_mod.load_delegate = _no_delegate
    interp_mod.Interpreter = _CapturingInterpreter
    pkg = types.ModuleType("tflite_runtime")
    pkg.interpreter = interp_mod
    monkeypatch.setitem(sys.modules, "tflite_runtime", pkg)
    monkeypatch.setitem(sys.modules, "tflite_runtime.interpreter", interp_mod)
    monkeypatch.setitem(sys.modules, "pycoral", None)
    det = CoralObjectDetector(
        {
            "mode": "coral",
            "model_path": "/app/models/model_edgetpu.tflite",
            "cpu_model_path": "/app/models/efficientdet_lite0.tflite",
            "labels_path": None,
            "prefer_cpu": True,
        }
    )
    if not det._cpu_mode:
        pytest.skip("stubbed tflite did not land on the CPU tier: %s" % det.reason)
    return det


def test_cpu_tier_feeds_the_same_tensor_as_before(cpu_detector):
    rng = np.random.default_rng(7)
    frame = rng.integers(0, 256, (720, 1280, 3), dtype=np.uint8)
    cpu_detector._detect_cpu(frame, threshold=0.5)
    fed = cpu_detector.interpreter.fed
    ref = np.expand_dims(_old_order(frame, 300, 300)[0], axis=0)
    assert fed is not None
    assert np.array_equal(fed, ref)
