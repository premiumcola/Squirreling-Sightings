"""``atomic_write_json`` leaves no temp file behind when a write fails."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from app.io_utils import atomic_write_json


def _leftovers(d: Path) -> list:
    return sorted(p.name for p in d.iterdir() if ".tmp." in p.name)


def test_success_replaces_target_and_leaves_no_temp(tmp_path):
    target = tmp_path / "state.json"
    target.write_text('{"old": 1}')
    atomic_write_json(target, {"new": 2}, fsync=True)
    assert json.loads(target.read_text()) == {"new": 2}
    assert _leftovers(tmp_path) == []


def test_unserialisable_value_mid_dump_leaves_target_and_no_temp(tmp_path):
    target = tmp_path / "state.json"
    target.write_text('{"old": 1}')
    # json.dump streams: "a" is already written when "b" fails
    with pytest.raises(TypeError):
        atomic_write_json(target, {"a": "x" * 10000, "b": object()}, fsync=True)
    assert json.loads(target.read_text()) == {"old": 1}
    assert _leftovers(tmp_path) == []


def test_refused_replace_leaves_no_temp(tmp_path, monkeypatch):
    target = tmp_path / "state.json"

    def refuse(src, dst):
        raise PermissionError("replace refused")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(PermissionError):
        atomic_write_json(target, {"a": 1})
    assert not target.exists()
    assert _leftovers(tmp_path) == []
