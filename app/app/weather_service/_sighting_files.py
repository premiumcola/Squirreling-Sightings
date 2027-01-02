"""Which files belong to one weather sighting, and under which id.

The manifest's own FILE NAME is the truth. A boot migration once renamed
the sun timelapses on disk and left ``id``, ``clip_path`` and
``thumb_path`` inside the JSON as they were. Everything that went
through the stored id then looked for a file that does not exist: the
nightly sweep reported the same dozen videos as removed every night, pin
and delete answered 404, and one clip could not be played at all
(PF-78). So the sweep works on paths, and the listing hands out an id
that resolves.
"""

from __future__ import annotations

from pathlib import Path

#: Everything that may sit next to ``<name>.json``. Listed, not globbed,
#: so an unrelated file sharing the prefix is never deleted with it.
SIDECAR_EXTS = (".json", ".mp4", ".jpg", ".jpeg", ".webp", ".tracks.json", ".mp4.qa.json")


def sibling(manifest: Path, ext: str) -> Path:
    """``<name><ext>`` next to ``<name>.json``. Appended, never
    ``with_suffix``: a camera name may carry a dot of its own, and
    ``with_suffix`` would cut the name there."""
    return manifest.with_name(manifest.name[: -len(".json")] + ext)


def sighting_files(manifest: Path) -> list[Path]:
    """The files of this sighting that exist."""
    return [p for p in (sibling(manifest, ext) for ext in SIDECAR_EXTS) if p.exists()]


def repair_identity(entry: dict, manifest: Path) -> None:
    """Give ``entry`` the id and media paths its file name implies.

    Only for an entry whose stored id does not resolve to ``manifest``;
    ``entry["event_type"]`` must already be the display type. Changes the
    answer, not the file.
    """
    cam_id = manifest.parent.parent.name
    entry["id"] = f"{cam_id}__{entry['event_type']}__{manifest.name[: -len('.json')]}"
    for field, ext in (("clip_path", ".mp4"), ("thumb_path", ".jpg")):
        path = sibling(manifest, ext)
        if entry.get(field) and path.exists():
            entry[field] = f"weather/{cam_id}/{manifest.parent.name}/{path.name}"
