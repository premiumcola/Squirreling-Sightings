"""An event outlives the loss of ONE of its two files.

``purge_orphans`` runs on every start and used to delete the manifest as
soon as either the clip or the snapshot was gone. Species and label went
with it, although the other file was still there. Only an event with no
file left is an orphan.

``restore`` has the sibling case: the sweep once moved the contact sheet
``scrub/<id>.jpg`` over the real snapshot in the trash, so an entry that
lists both holds the sheet under the snapshot's name.
"""

from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from app import app_state
from app.storage import EventStore
from app.trash import restore

CAM, DAY, EID = "cam_a", "2026-08-01", "20260801-080000-000001"
REL = f"motion_detection/{CAM}/{DAY}/{EID}"
SHEET = (960, 540)
CLIP = (64, 48)


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = EventStore(str(tmp_path))
    monkeypatch.setattr(app_state, "store", s, raising=False)
    (tmp_path / REL).parent.mkdir(parents=True)
    return s


def _clip(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 5, CLIP)
    for _ in range(6):
        out.write(np.full((CLIP[1], CLIP[0], 3), 90, dtype=np.uint8))
    out.release()


def _image(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((size[1], size[0], 3), 120, dtype=np.uint8))


def _width(path) -> int:
    return cv2.imread(str(path)).shape[1]


def _manifest(path, **extra):
    event = {
        "event_id": EID,
        "camera_id": CAM,
        "labels": ["bird"],
        "bird_species": "Elster",
        "video_relpath": f"{REL}.mp4",
        "video_url": f"/media/{REL}.mp4",
        "snapshot_relpath": f"{REL}.jpg",
        **extra,
    }
    path.write_text(json.dumps(event), encoding="utf-8")


def _read(tmp_path) -> dict:
    return json.loads((tmp_path / f"{REL}.json").read_text(encoding="utf-8"))


def test_a_missing_snapshot_is_taken_from_the_clip(tmp_path, store):
    _clip(tmp_path / f"{REL}.mp4")
    _manifest(tmp_path / f"{REL}.json")

    assert store.purge_orphans() == 0
    assert _read(tmp_path)["bird_species"] == "Elster"
    assert _width(tmp_path / f"{REL}.jpg") == CLIP[0]


def test_a_missing_clip_leaves_an_image_event(tmp_path, store):
    _image(tmp_path / f"{REL}.jpg", CLIP)
    _manifest(tmp_path / f"{REL}.json")

    assert store.purge_orphans() == 0
    event = _read(tmp_path)
    assert event["bird_species"] == "Elster"
    assert not event["video_relpath"] and not event["video_url"]
    assert event["video_lost_relpath"] == f"{REL}.mp4"


def test_a_clip_still_being_converted_is_not_touched(tmp_path, store):
    _image(tmp_path / f"{REL}.jpg", CLIP)
    _manifest(tmp_path / f"{REL}.json", stage="encoding")

    assert store.purge_orphans() == 0
    assert _read(tmp_path)["video_relpath"] == f"{REL}.mp4"


def test_without_any_file_the_event_still_goes(tmp_path, store):
    _manifest(tmp_path / f"{REL}.json")
    assert store.purge_orphans() == 1


def test_a_timelapse_record_without_its_video_still_goes(tmp_path, store):
    # Rebuilt from the mp4 on every start, so nothing is lost with it.
    _image(tmp_path / f"{REL}.jpg", CLIP)
    _manifest(tmp_path / "motion_detection" / CAM / "tl_2026-08-01.json")
    assert store.purge_orphans() == 1


@pytest.mark.parametrize("sheet_first", [False, True])
def test_restore_replaces_a_contact_sheet_by_a_real_snapshot(tmp_path, store, sheet_first):
    entry = tmp_path / ".trash" / CAM / EID
    _clip(entry / f"{EID}.mp4")
    _image(entry / f"{EID}.jpg", SHEET)
    _manifest(entry / f"{EID}.json")
    images = [f"{REL}.jpg", f"motion_detection/{CAM}/{DAY}/scrub/{EID}.jpg"]
    if sheet_first:
        images.reverse()
    files = [f"{REL}.json", *images, f"{REL}.mp4"]
    (entry / "meta.json").write_text(json.dumps({"files": files}), encoding="utf-8")

    assert restore(CAM, EID)
    assert _width(tmp_path / f"{REL}.jpg") == CLIP[0]
    assert not entry.exists()
    assert store.purge_orphans() == 0
    assert _read(tmp_path)["bird_species"] == "Elster"


def test_restore_keeps_the_only_picture_when_the_clip_is_unreadable(tmp_path, store):
    entry = tmp_path / ".trash" / CAM / EID
    _image(entry / f"{EID}.jpg", SHEET)
    (entry / f"{EID}.mp4").write_bytes(b"not a video")
    files = [f"{REL}.jpg", f"motion_detection/{CAM}/{DAY}/scrub/{EID}.jpg", f"{REL}.mp4"]
    (entry / "meta.json").write_text(json.dumps({"files": files}), encoding="utf-8")

    assert restore(CAM, EID)
    assert _width(tmp_path / f"{REL}.jpg") == SHEET[0]
    assert sorted(p.name for p in (tmp_path / REL).parent.iterdir()) == [f"{EID}.jpg", f"{EID}.mp4"]
