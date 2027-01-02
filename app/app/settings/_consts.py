"""Constants shared between settings.defaults and settings.migrations.

These are pure data — kept in their own module so neither the defaults
builder nor the migration helpers carry the other's import. SettingsStore
itself does not import from here; consumers go through the merged
runtime view (export_effective_config / runtime_*)."""

from __future__ import annotations

from ..weather_episodes._consts import EPISODE_DEFAULTS

# Default Telegram push schema. Single source of truth feeding both
# fresh installs (build_defaults) and the additive backfill on existing
# data (migrate_telegram_push_defaults).
TELEGRAM_PUSH_DEFAULTS: dict = {
    "enabled": True,
    "rate_limit_seconds": 30,
    "quiet_hours": {"start": "22:00", "end": "07:00"},
    "night_alert": {
        "enabled": True,
        "armed_only": True,
        "use_sun": True,
        "lat": None,
        "lon": None,
        # Fallback window when use_sun is off or lat/lon missing.
        "start": "22:00",
        "end": "07:00",
    },
    "labels": {
        "person": {"push": True, "threshold": 0.85},
        "cat": {"push": False, "threshold": 0.80},
        "dog": {"push": True, "threshold": 0.80},
        "bird": {"push": False, "threshold": 0.90},
        "car": {"push": True, "threshold": 0.85},
        "squirrel": {"push": True, "threshold": 0.80},
        "motion": {"push": False, "threshold": 0.0},
    },
    # Recording ticker — one line when a clip starts, one when it ends.
    # A diagnostic aid for walk-in tests ("is it recording me right now,
    # and when can I go again?"), NOT an alert: it deliberately bypasses
    # the severity matrix, push thresholds, quiet hours and schedules,
    # since those are usually the very things being tested. Per-camera
    # `recording_ticker` overrides this. Set to False once testing is
    # done — in normal operation it is two extra messages per event.
    "recording_ticker": True,
    "daily_report": {"enabled": True, "time": "22:00"},
    "highlight": {"enabled": True, "time": "19:00"},
    "system": {"enabled": True},
    "timelapse": {"enabled": True},
    # Wetter-Sichtungen Push (Phase 3). Per-event toggles control whether
    # a successful weather clip triggers a Telegram send. min_score gates
    # everything — sightings below the bar are skipped regardless.
    "weather": {
        "enabled": True,
        "min_score": 0.4,
        "events": {
            "thunder": True,
            "heavy_rain": True,
            "snow": True,
            "fog": False,  # default off — pretty rare to be interesting
            # No `sunset` toggle: `_maybe_push_telegram` looks the event up
            # by the manifest's event_type, and no clip can carry
            # "sunset" any more (see WEATHER_DEFAULTS above).
        },
        "recap_push": True,  # ein Push pro fertigem Quartals-/Jahres-Recap
    },
}


# Server.location fallback — Nuremberg (project HQ). Only applied when
# the user hasn't entered coordinates; never overwrites existing values.
SERVER_LOCATION_DEFAULTS: dict = {
    "lat": 49.4521,
    "lon": 11.0767,
    "elevation": None,
}


# Global weather defaults. Same idempotent additive-merge pattern as
# TELEGRAM_PUSH_DEFAULTS — every key the WeatherService expects is
# backfilled on each load() so a fresh install and an upgraded install
# behave identically.
WEATHER_DEFAULTS: dict = {
    "enabled": True,
    "poll_interval": 300,
    "events": {
        # lightning_potential is the LIGHTNING POTENTIAL INDEX (LPI) after
        # Lynn & Yair (2010), a native ICON-D2 field: the vertical integral
        # of squared updraft velocity weighted by graupel concentration.
        # The unit is J/kg, which is what caused the error — it reads like
        # CAPE and is nothing like it. Published observed thunderstorm
        # cases run **0.2 to 0.8 J/kg**.
        #
        # The threshold here was 1000.0, i.e. roughly a thousandfold too
        # high: it could not fire for any storm that has ever existed. On
        # 2026-08-28 the operator watched a thunderstorm with visible
        # lightning and heavy rain while the archive stayed empty and the
        # panel read "Blitz-Potential 0 J/kg" — the sample at 12:53 was
        # 1 J/kg, ABOVE the published thunderstorm range, and still three
        # orders of magnitude under the bar.
        #
        # 0.2 is the BOTTOM of the observed band, so even the weakest
        # published thunderstorm case crosses it. LPI is ~0 outside
        # convection, so this is a signal, not a noise floor. See migrate_thunder_lpi_scale() — a
        # value this wrong is a bug, not a preference, so existing
        # installs are corrected rather than merely backfilled.
        "thunder": {"enabled": True, "threshold": 0.2, "cooldown_min": 30},
        "heavy_rain": {"enabled": True, "threshold": 5.0, "hysteresis": 1.0, "cooldown_min": 30},
        "snow": {"enabled": True, "threshold": 0.5, "cooldown_min": 60},
        # Gusts in km/h. 60 sits just under Beaufort 8 ("stürmischer
        # Wind", 62 km/h) so a gale is caught as it arrives, and far
        # above the 22–26 km/h that is an ordinary breezy afternoon here.
        # This event feeds the EPISODE ARCHIVE only — `_detection._detect`
        # has no `storm` branch, so it deliberately produces no weather
        # clip and no push. It exists because a squall that peaked at
        # 65 km/h on 2026-08-28 could not be archived at all: gusts were
        # charted but had no threshold behind them.
        "storm": {"enabled": True, "threshold": 60.0, "cooldown_min": 60},
        "fog": {"enabled": True, "vis_max_m": 1000, "contrast_max": 0.25, "cooldown_min": 90},
        # `sunset` removed. The score-based sunset EVENT was retired when
        # sunrise/sunset content moved to the sun-timelapse pipeline —
        # `_detection._detect` stopped dispatching it and EVENT_LABEL_DE
        # dropped the key, so the poll loop cannot reach it. The five
        # tunables kept being seeded here regardless: alt_min, alt_max,
        # min_duration_min, cooldown_min and an `enabled` flag that
        # enabled nothing. `_detect_sunset` itself is still parked in
        # _detection.py for a possible re-enable; only the settings
        # surface is gone.
    },
    "clip": {
        "pre_roll_s": 5,
        "post_roll_s": 5,
        "fps": 15,
        "width": 1280,
    },
    "api": {
        "base_url": "https://api.open-meteo.com/v1/forecast",
        "model": "icon_d2",
        "timezone": "Europe/Berlin",
    },
    # Global cost caps for the per-camera event-timelapse pre-roll ring
    # (the per-camera window itself lives in EVENT_TL_DEFAULTS).
    #   prebuffer_max_mb — hard ceiling per camera ring. At interval_s=8
    #     a 15-min window is 113 frames; a 2560x1440 JPEG at quality 92
    #     runs 0.6–1.5 MB, so ~90 MB typical and ~170 MB worst case. The
    #     cap evicts by bytes as well as by frame count so an unusually
    #     detailed scene cannot outgrow the budget.
    #   watch_grace_min  — how long a single "elevated risk" poll keeps
    #     the ring alive in `armed` mode. Longer than the 5-min poll
    #     interval on purpose: it is what stops a flickering forecast
    #     from repeatedly wiping a half-full ring.
    "event_timelapse": {
        "prebuffer_max_mb": 256,
        "watch_grace_min": 30,
    },
    # Storm-episode archive (app/app/weather_episodes). The weather
    # history is a rolling 30-day window; these knobs decide what gets
    # lifted out of it into the permanent archive before it rolls.
    #   pre_min / post_min — minutes of curve kept around the episode.
    #     The build-up is the part worth comparing across years.
    #   settle_min         — how long every metric must stay below its
    #     threshold before the episode counts as over. Without it a
    #     pulsing storm fragments into six separate episodes.
    # Sourced from the package that consumes them, not restated here —
    # a second copy of these numbers drifts the moment one is tuned.
    "episodes": dict(EPISODE_DEFAULTS),
}


# Per-category weather-media retention (Wetter-Wartung). Additively
# backfilled alongside WEATHER_DEFAULTS — see migrate_weather_defaults.
#
# The legacy blanket pair (`retention_days` / `auto_cleanup_enabled`)
# stays: `auto_cleanup_enabled` remains the single master switch for
# the whole sweep, and `retention_days` is the fallback bucket a
# category resolves to when its own key is somehow absent (a
# hand-edited settings.json, or a category added after the install's
# last migration ran) — see resolve_category_days() in
# weather_service/_retention.py. It is never removed or reinterpreted.
#
# The four categories have genuinely different natural lifetimes:
#   retention_sightings_days        — raw thunder/heavy_rain/snow/fog
#     clips (weather_service/_clip.py). Cheap, frequent, short — kept
#     at the old blanket default.
#   retention_event_timelapses_days — thunder_rising/front_passing/
#     storm_front (_event_tl_encode.py). Rarer and heavier than a raw
#     clip, curated by the recap picker's own higher per-type cap
#     (RecapsMixin._EVENT_TL_TRIGGERS) — worth a little longer.
#   retention_sun_timelapses_days   — sunrise/sunset (_sun_tl/). The
#     most frequent (opt-in cameras produce one a day) and least
#     individually precious — SHORTER than the blanket default, per
#     the explicit ask that a daily sunrise/sunset not eat 90 days of
#     disk by default.
#   sun_timelapses_keep_every_days  — beyond that window the best video
#     per camera and phase stays for every span of this many days, so the
#     archive holds all seasons („wie von vögeln zu jeder jahreszeit").
#     0 = off. About 1.5 GB a year for two cameras.
#   retention_recaps_days           — quarterly/yearly compilations
#     (_recaps.py). A flat day-count is the wrong unit for something
#     that fires 4x/year, so this is a generous flat floor ONLY; the
#     sweep additionally never deletes the WEATHER_RECAP_MIN_KEEP most
#     recent recaps regardless of age (weather_service/_retention.py)
#     — a period-aware guarantee layered on top of the flat number
#     rather than a full period-cadence calculation.
WEATHER_RETENTION_DEFAULTS: dict = {
    "retention_days": 90,
    "auto_cleanup_enabled": True,
    "retention_sightings_days": 90,
    "retention_event_timelapses_days": 120,
    "retention_sun_timelapses_days": 21,
    "sun_timelapses_keep_every_days": 7,
    "retention_recaps_days": 400,
    # Manual events are authored by hand and cost a few hundred bytes;
    # they were swept by nothing at all until now (the sweep walked
    # camera DIRECTORIES and manual_events/ holds flat files).
    "retention_manual_events_days": 400,
}


# Keys mirror camera_runtime._consts._PROFILES and the frontend's
# _TL_PROFILES_DEF — all three lists must carry the same profile names or
# a profile is configurable somewhere and inert everywhere else.
# Shipped timelapse profile defaults. Mirror of _TL_PROFILES_DEF in
# web/static/js/camedit/timelapse-settings.js — the two disagreed on
# `custom` and the backend's copy was the wrong one.
#
# Every entry has to satisfy period_seconds >= target_seconds * FIXED_FPS
# * MIN_INTERVAL_S, or the 8 s capture floor clamps the profile and the
# operator gets a shorter video than the label promises. `custom` shipped
# 600 s / 30 s at 15 fps → 1.33 s raw interval → clamped to 8 s → 75
# frames → a FIVE-second video behind one WARNING, a silent 6× cut.
#
# The floor is what keeps the capture loop from competing with detection,
# so the floor stays and the shipped period moves: 3600 s is the shortest
# window that yields the advertised 30 s at exactly the 8 s floor
# (3600 / 8 = 450 = 30 × 15), and it is what the UI has always offered as
# the `custom` default. test_shipped_profile_defaults_are_never_clamped
# pins the invariant for all six.
TL_DEFAULT_PROFILES = {
    "daily": {"enabled": False, "target_seconds": 60, "period_seconds": 86400},
    "weekly": {"enabled": False, "target_seconds": 180, "period_seconds": 604800},
    "monthly": {"enabled": False, "target_seconds": 300, "period_seconds": 2592000},
    "quarterly": {"enabled": False, "target_seconds": 600, "period_seconds": 7776000},
    "yearly": {"enabled": False, "target_seconds": 900, "period_seconds": 31536000},
    "custom": {"enabled": False, "target_seconds": 30, "period_seconds": 3600},
}


# Per-class detection-score floor. Snapshot constant so reads from
# default_camera don't accidentally mutate the source dict if a caller
# pokes at it.
LABEL_THRESHOLD_DEFAULTS = {
    "person": 0.45,
    "cat": 0.55,
    "bird": 0.45,
    "squirrel": 0.45,
}
# N-of-M sliding-window defaults per class. Bird + squirrel run with
# smaller windows (they cross the frame in seconds; 3-of-5 would
# often miss them); person/cat get the conservative 3-of-5 floor.
CONFIRMATION_WINDOW_DEFAULTS = {
    "person": {"n": 3, "seconds": 5.0},
    "cat": {"n": 3, "seconds": 5.0},
    "bird": {"n": 2, "seconds": 4.0},
    "squirrel": {"n": 2, "seconds": 3.0},
}


# THR-1 · per-camera keys landed in one go so six follow-up packages
# don't each have to edit defaults.py. Only the keys and their defaults
# live here — the logic that reads them ships with the package that
# needs it.
#   push_thresholds — per-label Telegram push floor for THIS camera.
#     {} = fall back to the global telegram.push.labels[*].threshold.
#     A workshop cam and a bird feeder are metres vs. tens of metres
#     away from their subjects; one global person threshold cannot
#     serve both. Resolution order lives in app/app/thresholds.
#     THR-3 landed: telegram_bot/_outbound/_event_alert resolves the
#     push gate through `resolve_effective`, so this key is LIVE — it
#     is the camera layer, and the Netz panel writes exactly it.
#   hybrid_mode     — off|shadow|merge, HYB-2's TPU+CPU dual pass.
#   label_veto      — LEARN-1's per-label suppression map.
HYBRID_MODE_DEFAULT = "off"
CAMERA_THRESHOLD_KEY_DEFAULTS: dict = {
    "push_thresholds": {},
    "hybrid_mode": HYBRID_MODE_DEFAULT,
    "label_veto": {},
}

# NETZ · the four per-camera keys the Erkennungsnetz owns.
#
#   role        — "security" | "wildlife". Decides whether the person
#                 safety floor applies to the AUTOMATIC path. Default is
#                 "security", the safe direction: a camera nobody has
#                 classified is treated as one an intruder could trip.
#   net_pin     — {label: {E, ts, by}} — axes the operator dragged by
#                 hand. A pin is permanent and the learner never writes
#                 a pinned axis. No timeout: a value that silently
#                 reverts after 30 days destroys trust.
#   net_adapted — {label: {E, ts}} — what the nightly learner applied.
#                 Feeds the ladder's `adapted` layer, which ranks BELOW
#                 `camera`, so a pin physically outranks the learner.
#   net_auto    — per-camera master switch for the learner. Default on;
#                 off means it only proposes and never writes.
#
# Kept OUT of CAMERA_THRESHOLD_KEY_DEFAULTS on purpose: that map is
# applied with `cam.get(key) or default`, which would silently resurrect
# a `net_auto: false` the operator deliberately set.
NET_AUTO_DEFAULT = True
CAMERA_ROLE_DEFAULT = "security"
CAMERA_NET_KEY_DEFAULTS: dict = {
    "role": CAMERA_ROLE_DEFAULT,
    "net_pin": {},
    "net_adapted": {},
    "net_auto": NET_AUTO_DEFAULT,
}

# THR-1 · CORP-2's per-label daily cap on retained corpus samples.
# Lives in the storage section next to retention_days.
CORPUS_QUOTA_PER_LABEL_DAY_DEFAULT = 50

# How many CONFIRMED clips of one bird species are worth keeping in full
# before the next sighting of that species stops being recorded as video
# at all (see camera_runtime/_recording_step.py::_start_clip and
# detection_feedback.species_sample_count). Deliberately NOT the same
# knob as corpus_quota_per_label_day above — that one is a daily rate
# for the (unbuilt) CORP-2 training corpus and is per LABEL; this is a
# lifetime cap, per SPECIES, that gates the Mediathek archive itself.
# Operator's own numbers: "wenn man zwanzig zwanzig von einem hat, dann
# nur noch eins" — 25 sits in the middle of the 20-30 range given.
BIRD_SPECIES_VIDEO_CAP_DEFAULT = 25

# How many operator-CONFIRMED videos of one bird species are needed
# before the quiet Telegram "Frage" stops ALWAYS forcing a question
# through for that species (see telegram_bot/_outbound/_question.py::
# QuestionMixin._species_rare_override). Below this count, a sighting
# of the species is asked about regardless of the class-level daily
# budget / per-class gap / and even a confident ALARM-band score — the
# same never-pruned counter `bird_species_video_cap` above reads from
# (`species_video_count.confirmed_video_count`). 0 turns the override
# off entirely (see the `n <= 0` check next to it — a `cap <= 0` style
# None-check, not an `or` fallback).
BIRD_SPECIES_ASK_UNTIL_DEFAULT = 5

# Retention keeps the newest N clips per bird species, videos first
# (species_board.proof_event_ids), plus one per span of EVERY_DAYS days;
# the recording gate lets one clip per span past the cap. 0 = no spans.
# Roman: „eins pro woche bleibt … vögel aus allen jahreszeiten".
BIRD_SPECIES_KEEP_CLIPS_DEFAULT = 10
BIRD_SPECIES_KEEP_EVERY_DAYS_DEFAULT = 7
#: Window for a clip with a bird the classifier could not name. Shorter
#: than the main window on purpose — „die können früher weg! - sagen wir
#: 60 tage - ich muss die halt davor einsortieren" (Roman, 31.12.2026).
#: Sorting one in (a species or a verdict) takes it out of this group.
UNNAMED_BIRD_RETENTION_DAYS_DEFAULT = 60
STORAGE_DEFAULTS: dict = {
    "corpus_quota_per_label_day": CORPUS_QUOTA_PER_LABEL_DAY_DEFAULT,
    "bird_species_video_cap": BIRD_SPECIES_VIDEO_CAP_DEFAULT,
    "bird_species_ask_until_count": BIRD_SPECIES_ASK_UNTIL_DEFAULT,
    "bird_species_keep_clips": BIRD_SPECIES_KEEP_CLIPS_DEFAULT,
    "bird_species_keep_every_days": BIRD_SPECIES_KEEP_EVERY_DAYS_DEFAULT,
}

# Kamera-Timelapses. 0 is not "delete immediately" here — it is the
# explicit OFF position of this one knob, rendered as "Nie löschen" and
# short-circuited before the sweep ever computes a cutoff
# (timelapse_retention.sweep_camera_timelapses).
#
# It ships as 0 on purpose. `storage_retention._collect_expired` has
# always skipped every `tl_*` id, so a camera timelapse has never been
# deleted by anything on any install; turning that into a 14-day sweep
# by shipping a non-zero default would delete years of footage on the
# first night after an upgrade, silently. The category is now
# CONFIGURABLE, not newly mortal — mortality is an act the operator
# performs on a screen that shows the number.
CAMERA_TIMELAPSE_RETENTION_DAYS_DEFAULT = 0

#: Additive backfill for the `storage` section, applied by
#: `settings/retention_migration.py`. Deliberately NOT carrying
#: `retention_days`: see that module for why seeding it would change
#: which config layer wins.
STORAGE_RETENTION_DEFAULTS: dict = {
    "retention_camera_timelapses_days": CAMERA_TIMELAPSE_RETENTION_DAYS_DEFAULT,
    # Additive too: an install from before this cap existed gets the
    # shipped default rather than an absent key silently reading as
    # "uncapped" until the operator happens to open the panel.
    "bird_species_video_cap": BIRD_SPECIES_VIDEO_CAP_DEFAULT,
    # Same reasoning: an install from before the rare-species override
    # existed gets the shipped default rather than an absent key
    # silently reading as "0 = off".
    "bird_species_ask_until_count": BIRD_SPECIES_ASK_UNTIL_DEFAULT,
    "bird_species_keep_clips": BIRD_SPECIES_KEEP_CLIPS_DEFAULT,
    "bird_species_keep_every_days": BIRD_SPECIES_KEEP_EVERY_DAYS_DEFAULT,
    "retention_unnamed_bird_days": UNNAMED_BIRD_RETENTION_DAYS_DEFAULT,
}

#: Soft-delete grace period. `trash._DEFAULT_GRACE_DAYS` imports this so
#: the sweep's fallback and the seeded value can never drift apart.
TRASH_DEFAULTS: dict = {
    "grace_days": 7,
}


# Per-camera sun-timelapse defaults — both phases off until the user
# opts in.
# `window_min` is deliberately absent. It used to be seeded here as 30
# while the capture path sized every window from
# _SUN_TL_LOCKED_WINDOW_MIN (75) and never read the stored value — so
# the only thing the key ever did was make the preview row and the
# Telegram card quote a window 45 minutes shorter than the recording.
# Legacy settings.json files keep whatever they carry; nothing reads it.
# E1 · interval_s 3 → 8 (defeats the Reolink snapshot-API cache that
# bursts up to 14 identical frames on a 3 s pull), fps 25 → 15
# (matches the cross-system fixed output rate so the encoder doesn't
# have to "stretch" against a dedup-shortened frame budget). See
# settings/migrations.py · _migrate_timelapse_intervals for the
# matching clamp on legacy settings.json files.
SUN_TL_DEFAULTS: dict = {
    "sunrise": {"enabled": False, "interval_s": 8, "fps": 15},
    "sunset": {"enabled": False, "interval_s": 8, "fps": 15},
}


# Per-camera event-timelapse defaults — opt-in master switch + per-trigger
# toggles. Default OFF so existing weather cameras don't suddenly start
# producing 60-min timelapses without explicit consent.
# E1 · interval_s 6 → 8, fps 24 → 15 — same rationale as SUN_TL above.
#
# prebuffer_min / prebuffer_mode — pre-roll ring buffer. A storm only
# reveals itself once it has arrived, so a forward-only capture misses
# the build-up entirely. The ring keeps the last `prebuffer_min` minutes
# and discards the rest until a trigger fires, at which point the frames
# are retained and the capture continues forward. Modes:
#   off    — no ring; forward-only (behaviour before this key existed).
#   armed  — DEFAULT. Ring spins only while the forecast shows elevated
#            risk. The triggers read 60–90 min ahead, so the watch
#            predicate normally arms hours before a trigger can fire;
#            this gets the same pre-roll at a fraction of the duty cycle.
#   always — ring spins 24/7 for every opted-in camera.
# Backfilled additively by migrate_weather_defaults, so a camera that
# predates the keys lands on 15 min / armed rather than on "no pre-roll".
EVENT_TL_DEFAULTS: dict = {
    "enabled": False,
    "window_min": 60,
    "interval_s": 8,
    "fps": 15,
    "prebuffer_min": 15,
    "prebuffer_mode": "armed",
    "triggers": {
        "thunder_rising": True,
        "front_passing": True,
        "storm_front": True,
    },
}


# Per-class severity matrix — one of "off" / "info" / "alarm" per
# supported class (person, cat, bird, squirrel, dog, car, motion).
# Replaces the four-valued alarm_profile string. The mapping below
# mirrors the previous profile semantics so an upgrade with a legacy
# alarm_profile lands on the equivalent matrix without the user having
# to redo their notification config:
#   hard:   person/car=alarm, animals=off, motion=off
#   medium: person/car=alarm, animals=info, motion=off
#   soft:   person=alarm, car=info, animals=info, motion=info
#   info:   animals=info, person/car/motion=off
ALARM_PROFILE_TO_SEVERITY = {
    "hard": {
        "person": "alarm",
        "car": "alarm",
        "cat": "off",
        "bird": "off",
        "squirrel": "off",
        "dog": "off",
        "motion": "off",
    },
    "medium": {
        "person": "alarm",
        "car": "alarm",
        "cat": "info",
        "bird": "info",
        "squirrel": "info",
        "dog": "info",
        "motion": "off",
    },
    "soft": {
        "person": "alarm",
        "car": "info",
        "cat": "info",
        "bird": "info",
        "squirrel": "info",
        "dog": "info",
        "motion": "info",
    },
    "info": {
        "person": "off",
        "car": "off",
        "cat": "info",
        "bird": "info",
        "squirrel": "info",
        "dog": "info",
        "motion": "off",
    },
}
