"""CSS build step — concatenates per-domain partials into one /static/app.css.

Source of truth is ``app/web/static/css/*.css``. The compiled file
``app/web/static/app.css`` is a build artifact and gitignored once the partials
exist. Build runs at server boot so a fresh clone + docker-compose up just
works without an explicit pre-step.

Load order is fixed and documented in ``app/web/static/css/README.md``:
    tokens → base → utilities → chrome → (domain partials, any order) → mobile

If the partials directory is empty (or missing), build is a no-op and the
existing ``app.css`` is left untouched. That guard keeps the build harmless
during the bootstrap phase before partials have been written.
"""

from __future__ import annotations

import logging
from pathlib import Path

# Authoritative load order. ``mobile.css`` MUST come last so its @media blocks
# override anything they need to. Domain partials in the middle can be in any
# order — CSS specificity, not source order, decides the cascade for them.
LOAD_ORDER = [
    # Elevation / z-index tokens — load FIRST so every later partial
    # can reference --z-modal / --z-toast etc. Pure variables, no
    # selectors yet.
    "00-elevation-tokens.css",
    # Typography tokens — load before class-tokens so future migrations
    # of partial files have access to --text-sm / --text-md / etc.
    "00-text-tokens.css",
    # Class-colour tokens — load FIRST so every later partial can
    # reference --class-person / --class-cat etc. Mirrors
    # core/class-colors.js.
    "00-class-tokens.css",
    # Zone + mask design tokens — load early so every later partial
    # can reference the --zone-stroke / --mask-stroke custom properties.
    "00-zone-tokens.css",
    "01-base.css",
    "02-hero.css",
    "03-dashboard.css",
    "04-coral-1.css",
    "05-chrome-dock.css",
    # 06-cam-edit-1.css was split into 6 topical partials in the
    # modular refactor. Order is alphabetical within the 06 family,
    # matching the original byte-by-byte concatenation.
    "06a-cam-edit-zones-masks.css",
    "06b-cam-edit-credentials.css",
    "06c-cam-edit-erkennung.css",
    "06d-cam-edit-alerting.css",
    "06e-cam-edit-filters.css",
    "06f-cam-edit-erkennung-aufnahme.css",
    "07-timelapse-1.css",
    "08-settings.css",
    "09-telegram-1.css",
    "10-timeline.css",
    "11-chrome-overlays.css",
    "12-sichtungen.css",
    "13-statistics.css",
    "14-mediathek-1.css",
    "15-coral-2.css",
    "16-cam-edit-2.css",
    "17-timelapse-2.css",
    "18-telegram-2.css",
    "19-weather-1.css",
    "20-mediathek-2.css",
    "21-weather-2.css",
    "22-cam-edit-3.css",
    "23-weather-3.css",
    # Wetterdaten-chart drag-zoom: reset chip, "als Ereignis speichern"
    # form, and the manual-event view modal. Letter suffix matches the
    # existing 06a-06f / 24b family — an additive companion to
    # 23-weather-3.css, not a rewrite of it.
    "23b-weather-zoom.css",
    # Ambient weather behind that same save panel (rain / snow / fog /
    # lightning, driven by the category chips). Loads AFTER 23b because
    # it adds the containment the backdrop needs to the panel rule 23b
    # owns — keeping it here means deleting one file removes the whole
    # feature.
    "23c-weather-fx.css",
    "24-cam-edit-4.css",
    # Gewitter-Archiv — sits before 25-mobile.css so every mobile
    # override there still wins the cascade. Letter suffix matches the
    # existing 06a–06f / 30a–30g families.
    "24b-storms.css",
    "25-mobile.css",
    # Stage 6 — the merged Mediathek + Wetter-Ereignisse library grid.
    # New selectors only (no re-declared .media-filter-bar/.media-grid
    # rule), so loading after 25-mobile.css cannot undo its overrides.
    "26-library-merge.css",
    "27-coral-test-modes.css",
    "28-quests.css",
    "29-birds.css",
    # P23 · 30-lightbox-video.css (1964 lines, 52× !important) split
    # into 5 sibling files at the same load position. Each ≤ 600 lines.
    # R23 · 30a-lightbox-frame.css deleted. Every rule in it was scoped
    # under .lb-fs-video (a class nothing adds any more — four removes,
    # one contains, zero adds) or under #lightboxTopBar, which the
    # markup renders `hidden` and JS only ever re-hides. Its own
    # `#lightboxTopBar[hidden] { display: none }` cancelled the base
    # `display: flex`, so dropping the file leaves the UA rule in
    # charge and the bar stays hidden exactly as before.
    "30b-lightbox-time.css",
    "30c-lightbox-meters.css",
    "30d-lightbox-shell.css",
    "30e-lightbox-live.css",
    # SIMU-01 · 5-zone DOM skeleton for the Live-Detect modal.
    "30f-live-detect-skeleton.css",
    # F · MediaView shared shell chrome (title bar, stage, mode
    # indicator, unified + class legends, re-trigger, panel-tab accents).
    "30g-mediaview-shell.css",
    # Recorded player chrome in the native player's visual language
    # (centre transport, elapsed / −remaining, auto-hide). After 30g so
    # it can fold the stage-corner clusters that file pins into the same
    # auto-hide group.
    "30h-mediaview-player.css",
    # Telemetrie-Panel (Cluster 6 + Kostenzeile unter dem Modus-Schalter).
    "31-mediaview-telemetry.css",
    # NETZ · Erkennungsnetz (Radar + Drag) und sein Verlaufs-Archiv.
    "32-netz.css",
    "33-netz-archiv.css",
    # Mediathek-Verwaltung — the unified Aufbewahrungs-Formular.
    # After 25-mobile.css like every other late partial, so its own
    # min-width query is the one that decides the row layout.
    "34-retention.css",
    "34b-number-scrub.css",
    # '?' shortcut-help overlay (PC-tier only) — mounted straight onto
    # document.body above #lightboxModal, so it just needs the shared
    # --z-modal-action token from 00-elevation-tokens.css, already
    # loaded first.
    "35-mediaview-shortcut-help.css",
    # The unified video player (js/vplayer/) — recorded clips, live view
    # and the detection simulation in one shell. Split into shell /
    # timeline / panels up front rather than after the fact, the way
    # 30f-live-detect-skeleton.css was not. Last in the order, so during
    # the rollout these rules can only ADD to the cascade and cannot
    # disturb the player they replace while both are on disk.
    "36a-vplayer-shell.css",
    "36b-vplayer-timeline.css",
    "36c-vplayer-panels.css",
    # "Vogel-Nachanalyse" maintenance panel. Late in the order because
    # it only adds — the report body reuses 20-mediathek-2.css's .mi-*
    # rules and this partial holds nothing that needs to win a cascade.
    "37-replay-batch.css",
    # The stale-build bar (core/version-guard.js). Last, and deliberately
    # so: it is the one surface that must render correctly even when the
    # rest of the page is from an older build, because that is exactly
    # when it appears.
    "38-version-bar.css",
    # The species-correction sheet (mediaview/panels/species-picker.js) —
    # mounted straight onto document.body like 35's shortcut-help panel,
    # so it only needs to sit near the end of the cascade, not inside
    # the mediaview/mediathek slabs it is reachable from.
    "39-species-picker.css",
    # The "Vogelarten" species grid (mediathek/_species-grid.js) — a new
    # Mediathek overview state (#mediaSpeciesGrid), so it needs to load
    # after 25-mobile.css like every other late partial to keep its own
    # 480px override authoritative.
    "40-species-grid.css",
    # Die Identitäten-Karte (identities/) in den Einstellungen. Sitzt in
    # einer .set-section, deren Abstände 08-settings.css setzt — also nach
    # 25-mobile.css, damit die eigenen Rasterregeln stehenbleiben.
    "41-identities.css",
]


def _warn_unregistered(partials_dir, log) -> list:
    """Name every partial on disk that LOAD_ORDER does not mention.

    LOAD_ORDER is an explicit list, so a new partial that nobody adds to
    it is simply not compiled — no error, no warning, and `app.css` is
    byte-identical to the previous build, which means even the "rebuilt
    from N partials" line does not move. The author sees their file in
    the directory, the browser never sees a single one of its rules, and
    the symptom is a specific block of styling missing while everything
    around it is current.

    Cheap to detect and impossible to notice otherwise, so: say it out
    loud. Returns the orphans so a test can assert there are none.
    """
    try:
        on_disk = {p.name for p in partials_dir.glob("*.css")}
    except Exception:
        return []
    orphans = sorted(on_disk - set(LOAD_ORDER))
    if orphans:
        log.warning(
            "[css] %d Partial(s) liegen im Ordner, stehen aber nicht in LOAD_ORDER "
            "und werden NICHT kompiliert: %s",
            len(orphans),
            ", ".join(orphans),
        )
    return orphans


_BANNER = (
    "/* GENERATED FILE — do not edit. Source of truth: app/web/static/css/*.css\n"
    " * Run scripts/build_css.py (or restart the server) to regenerate.\n"
    " */\n"
)


def _repo_static_dir() -> Path:
    """Locate ``app/web/static`` relative to this module.

    Layout: ``<repo>/app/app/css_builder.py`` → static is two parents up at
    ``<repo>/app/web/static``."""
    return Path(__file__).resolve().parent.parent / "web" / "static"


def build_css(*, log: logging.Logger | None = None) -> bool:
    """Concatenate partials → app.css. Returns True if a write happened."""
    static_dir = _repo_static_dir()
    partials_dir = static_dir / "css"
    out_path = static_dir / "app.css"

    if not partials_dir.is_dir():
        if log:
            log.debug("[css] partials dir missing — skipping build")
        return False

    # BEFORE the build, and unconditionally — the report below only runs
    # when the output actually changes, and an orphan-only commit
    # produces byte-identical output. The one case that most needs the
    # warning is the one that would never reach it.
    if log:
        _warn_unregistered(partials_dir, log)

    chunks: list[str] = [_BANNER]
    found = 0
    missing: list[str] = []
    for name in LOAD_ORDER:
        p = partials_dir / name
        if not p.exists():
            missing.append(name)
            continue
        body = p.read_text(encoding="utf-8")
        if not body.endswith("\n"):
            body += "\n"
        chunks.append(f"/* ═══ {name} ═══ */\n{body}")
        found += 1

    if found == 0:
        if log:
            log.debug("[css] no partials present — skipping build (app.css untouched)")
        return False

    # Same reasoning: a partial listed but absent is a shipped stylesheet
    # one file short, and it was reported only as a parenthetical on an
    # INFO line that a no-op build never prints.
    if missing and log:
        log.warning(
            "[css] %d Partial(s) stehen in LOAD_ORDER, fehlen aber auf der Platte: %s",
            len(missing),
            ", ".join(missing),
        )

    new_content = "\n".join(chunks)
    if out_path.exists() and out_path.read_text(encoding="utf-8") == new_content:
        if log:
            log.debug("[css] app.css already current (%d partials)", found)
        return False

    out_path.write_text(new_content, encoding="utf-8")
    if log:
        log.info("[css] rebuilt app.css from %d partials", found)
    return True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    build_css(log=logging.getLogger("css"))
