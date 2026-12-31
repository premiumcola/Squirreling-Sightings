"""Shared EdgeTPU-delegate helper for the three detector tiers.

pycoral is the canonical Coral binding, but it only publishes wheels for
Python 3.7-3.9 and the image runs 3.11 — so tier 1 always fails here and
the stick sits idle while inference runs on CPU. The same silicon is
reachable from plain tflite-runtime by loading libedgetpu as an external
delegate, which needs no pycoral and therefore no second Python-3.9
image. Detectors use this as tier 1b, between pycoral and the CPU
fallback.

The delegated interpreter exposes the ordinary tflite Interpreter API
(set_tensor / invoke / get_tensor), so callers reuse their existing
tflite parse path unchanged — only the interpreter construction differs.
"""

from __future__ import annotations

import logging
import platform

log = logging.getLogger(__name__)

# Why the second-stage classifiers default to prefer_cpu=True.
#
# An Edge TPU caches model parameters in roughly 8 MB of on-chip SRAM.
# The three models this project ships — the COCO detector, the iNat bird
# classifier and the ImageNet wildlife classifier — do not fit there
# together, so every switch between them rewrites that cache across USB.
# The live loop switches inside a SINGLE frame: detect (COCO) →
# classify_crop (MobileNet) → _refine_wildlife_bbox (COCO again).
#
# The detector runs on every frame and belongs on the TPU. The two
# classifiers run only on gated frames — a bird detection, or the
# wildlife gate opening — so their per-call latency barely matters, and
# a 5950X with 32 threads at ~2% load absorbs them without noticing.
# Keeping ONE model resident on the TPU is worth far more than making
# the rare classifier call fast.
#
# Override per stage with `prefer_cpu: false` in the processing config.
_CLASSIFIER_CPU_NOTE = "second-stage classifiers default to CPU; see comment above"

# libedgetpu ships under a different filename per platform — the same
# table pycoral uses. Only the current platform's name is tried: walking
# all three on Linux logged the LAST miss ("edgetpu.dll: cannot open
# shared object file") and buried the real libedgetpu.so.1 error, which
# sent the 2026-12-31 Coral outage looking for a missing library.
_DELEGATE_LIBS = {
    "Linux": "libedgetpu.so.1",
    "Darwin": "libedgetpu.1.dylib",
    "Windows": "edgetpu.dll",
}


def delegate_lib_name() -> str:
    """libedgetpu's filename on this platform (Linux name as fallback)."""
    return _DELEGATE_LIBS.get(platform.system(), _DELEGATE_LIBS["Linux"])


def make_delegate_interpreter(model_path: str, device: str | None = None):
    """Return an EdgeTPU-delegated tflite Interpreter, or None.

    Returns None rather than raising whenever the TPU route is
    unavailable — no compiled model, no libedgetpu, no stick plugged in —
    so every caller can fall through to its CPU tier unchanged.
    """
    if not model_path or "_edgetpu" not in model_path:
        # A delegate attached to a non-compiled model loads fine but runs
        # every op on CPU, which would report "TPU active" while
        # delivering CPU latency. Refuse rather than lie about the mode.
        return None
    try:
        import tflite_runtime.interpreter as tflite  # type: ignore
    except Exception as e:
        log.warning("[det] tflite-runtime nicht importierbar für EdgeTPU-Delegate: %s", e)
        return None
    options = {"device": device} if device else {}
    lib = delegate_lib_name()
    try:
        delegate = tflite.load_delegate(lib, options)
        interp = tflite.Interpreter(model_path=model_path, experimental_delegates=[delegate])
        interp.allocate_tensors()
        return interp
    except Exception as e:
        # Actionable: the model IS edgetpu-compiled, so the operator
        # expects the TPU. Surface why it did not engage instead of
        # dropping to CPU silently — that silence is what hid an idle
        # stick for months.
        log.warning("[det] EdgeTPU-Delegate nicht verfügbar (%s, %s): %s", model_path, lib, e)
        return None
