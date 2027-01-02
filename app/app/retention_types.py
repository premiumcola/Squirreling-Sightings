"""The two record types of ``retention_catalog``: a row of the
Mediathek-Verwaltung panel and the titled group it sits in."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetentionRow:
    """One configurable retention window.

    ``section`` / ``field`` are the settings.json coordinates — also what
    the rendered control carries as ``data-section`` / ``data-field``, so
    a save is a straight DOM walk. ``fallback_field`` is the key inside
    the same section consulted when ``field`` is literally absent (the
    weather categories defer to the legacy blanket ``retention_days``,
    which a real install may still be the only thing carrying a number).
    """

    key: str
    section: str
    field: str
    label: str
    hint: str
    group: str
    default: int
    minimum: int
    maximum: int
    #: The nightly-sweep widening-guard key this row is enforced under.
    #: Empty for a row that governs something OTHER than an unattended
    #: deletion window (e.g. a live record-time cap) — ``acknowledge_payload``
    #: skips those, since the guard exists only to stop a sweep from
    #: silently deleting more than the operator last confirmed.
    runtime_key: str
    fallback_field: str | None = None
    #: True when ``0`` is a legitimate value meaning "nie löschen" rather
    #: than the "delete everything" hazard ``MIN_RETENTION_DAYS`` refuses.
    off_at_zero: bool = False
    #: Unit word shown after the number. "Tage" for every existing
    #: retention window; a row measuring something else (clip counts,
    #: say) names its own.
    unit: str = "Tage"


@dataclass(frozen=True)
class RetentionGroup:
    """A titled block of rows, optionally with its own Auto-Cleanup
    switch. Two switches, not one: ``storage.auto_cleanup_enabled`` and
    ``weather.auto_cleanup_enabled`` gate two independent nightly sweeps
    and were separately settable before this panel existed. Collapsing
    them into a single master toggle would silently take that apart."""

    key: str
    title: str
    note: str
    rows: tuple[RetentionRow, ...]
    toggle_section: str = ""
    toggle_field: str = ""
