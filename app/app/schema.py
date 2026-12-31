"""
Input validation schemas for SettingsStore write methods.

Schema format
─────────────
Camera / Group schemas use tuples:
    {field_name: (expected_type, default_or_REQUIRED)}

Section schemas (for update_section) use bare types — all section fields are
treated as optional, they are only type-checked/coerced when present:
    {field_name: expected_type}

validate_and_coerce(data, schema) returns a NEW dict with validated and
coerced values. Unknown keys are passed through unchanged (forward-compatible).
Raises ValueError with a descriptive message on failure.
"""

from __future__ import annotations

# Sentinel for required fields. `object()` is unique so it can't collide
# with any real default value.
REQUIRED = object()

# Object classes the system can filter, label, badge, and chart. Frontend
# pill lists, server stats sets and event_logic mirror this — keep in sync.
KNOWN_OBJECT_LABELS: frozenset[str] = frozenset(
    {
        "person",
        "cat",
        "bird",
        "car",
        "dog",
        "squirrel",
    }
)


def _coerce(val, target_type, field_name: str):
    # list/dict cannot be safely coerced from scalar values
    if target_type in (list, dict):
        raise ValueError(
            f"Field {field_name}: expected {target_type.__name__}, got {type(val).__name__}"
        )
    # bool needs special handling: bool("false") is True in Python
    if target_type is bool:
        if isinstance(val, (int, float)):
            return bool(val)
        if isinstance(val, str):
            low = val.strip().lower()
            if low in ("true", "1", "yes", "on"):
                return True
            if low in ("false", "0", "no", "off", ""):
                return False
        raise ValueError(f"Field {field_name}: expected bool, got {type(val).__name__}")
    try:
        return target_type(val)
    except (TypeError, ValueError):
        # `from None` — the coercion-failure message is the only
        # interesting info here; the underlying TypeError trace is
        # noise that doesn't help the API caller diagnose what they
        # sent (validators always raise at the boundary).
        raise ValueError(
            f"Field {field_name}: expected {target_type.__name__}, got {type(val).__name__}"
        ) from None


def validate_and_coerce(data: dict, schema: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError(f"Expected object, got {type(data).__name__}")
    result = dict(data)
    for field, spec in schema.items():
        if isinstance(spec, tuple):
            field_type, marker = spec
            is_required = marker is REQUIRED
        else:
            field_type = spec
            is_required = False

        if field not in result:
            if is_required:
                raise ValueError(f"Missing field: {field}")
            continue

        val = result[field]
        if not isinstance(val, field_type) or (field_type is int and isinstance(val, bool)):
            # bool is an int subclass — reject bool→int passthrough explicitly
            result[field] = _coerce(val, field_type, field)

    return result


# ── Camera ─────────────────────────────────────────────────────────────────────

CAMERA_SCHEMA: dict = {
    "id": (str, REQUIRED),
    "name": (str, REQUIRED),
    # Free-form identity hints that feed into build_camera_id() and the
    # camera-edit form's live ID preview. Empty strings on legacy cameras
    # collapse to "unknown" segments in the canonical id, which is fine
    # because the migration runner picks up old folders by IP-octet match
    # regardless of these fields.
    "manufacturer": (str, ""),
    "model": (str, ""),
    "enabled": (bool, True),
    "rtsp_url": (str, ""),
    "snapshot_url": (str, ""),
    "username": (str, ""),
    "password": (str, ""),
    "location": (str, ""),
    # Whether this camera physically points outdoors. Default True —
    # most cameras in this wildlife-monitoring app watch a yard, porch
    # or driveway; the exception (e.g. an indoor "Werkstatt" cam) is
    # flipped to False explicitly. Read by
    # library._feed._outdoor_scope_ok to decide whether camera-agnostic
    # weather content (recap/manual/episode kinds, which carry
    # cam_id="") is relevant when the active Mediathek camera filter
    # scopes down to indoor-only cameras.
    "outdoor": (bool, True),
    "armed": (bool, True),
    "telegram_enabled": (bool, True),
    "mqtt_enabled": (bool, True),
    "resolution": (str, "auto"),
    "frame_interval_ms": (int, 350),
    "snapshot_interval_s": (int, 8),
    "bottom_crop_px": (int, 0),
    "motion_sensitivity": (float, 0.5),
    # Higher = more sensitive (smaller motions count). Used as a parallel
    # second-pass in _motion_detect when the wildlife classifier is on,
    # so e.g. a single squirrel jump can trigger the wildlife stage even
    # when the regular motion threshold doesn't fire. 0.0 → derived from
    # motion_sensitivity (40% more sensitive, capped at 1.0).
    "wildlife_motion_sensitivity": (float, 0.0),
    # Per-camera override for the wildlife classifier confidence floor.
    # 0.0 = use the global processing.wildlife.min_score (default 0.35).
    "wildlife_min_score": (float, 0.0),
    "motion_enabled": (bool, True),
    "detection_trigger": (str, "motion_and_objects"),
    "post_motion_tail_s": (float, 0.0),
    # 0 = inherit global processing.pre_motion_seconds (default 3.0). Seconds
    # of main-stream JPEG pre-roll spliced onto ffmpeg stream-copy motion
    # clips — see camera_runtime/_recording/_preroll.py.
    "pre_motion_seconds": (float, 0.0),
    # D3 · small-animal ROI/tiling re-detection mode (off|roi|2x2|3x3). The
    # D2 production pipeline runs this pass on the HD frame only when the
    # full-frame detect found nothing AND the D1 motion-blob tracker saw a
    # coherent moving subject. "off" = legacy full-frame-only behaviour.
    # NB: distinct from the runtime status field `detection_mode`
    # (coral/cpu/motion_only) — this is `roi_mode` to avoid clobbering it.
    "roi_mode": (str, "off"),
    # D3 · min net displacement (fraction of frame width) a motion blob must
    # travel for the D1 tracker to treat it as a coherent subject (vs in-place
    # wind shimmer) and escalate to the ROI pass. 0.0 = module default (0.04).
    "roi_min_net_disp_frac": (float, 0.0),  # 0 = use global default
    "detection_min_score": (float, 0.0),
    "alarm_profile": (str, ""),
    # Per-class severity matrix — one of "off" / "info" / "alarm" per
    # known class (person, cat, bird, squirrel, dog, car, motion). Empty
    # default; a one-time migration in settings_store derives a sensible
    # matrix from the legacy alarm_profile on first load. This replaces
    # the alarm_profile semantics (alarm_profile is still persisted for
    # backward compat but is no longer the source of truth).
    "class_severity": (dict, {}),
    # Whether a triggered event should be archived on disk. Default True
    # preserves the historical behaviour where the recording-schedule
    # action defaulted to on. Schedule_record (added alongside the
    # schedule split) gates this further by time of day.
    "recording_enabled": (bool, True),
    # Whether the camera's microphone is recorded onto the motion clip.
    # Default False and it must STAY False for existing cameras: a mic
    # pointed at a garden records the neighbours too, so this is an
    # explicit per-camera opt-in, never a migration. Read by
    # media_encode.build_reencode_cmd (AAC into the mp4, run by
    # camera_runtime/_recording/_ffmpeg_clip) and
    # _recording/_preroll.preroll_audio_wanted (silent AAC track on the
    # spliced-in lead-in so the two segments' stream layouts match). Only
    # the ffmpeg stream-copy path can honour it — the OpenCV fallback
    # writes decoded frames and has no audio to begin with.
    "record_audio": (bool, False),
    "object_filter": (list, []),
    "label_thresholds": (dict, {}),
    # Per-class N-of-M confirmation window. Schema default {} means "use
    # DetectionConfirmer's per-class fallbacks" so legacy settings.json
    # files load without crashing on the missing field.
    "confirmation_window": (dict, {}),
    # ── THR-1 · per-camera push floor, per label ─────────────────────────
    # {label: float}. Empty dict = "use the global
    # telegram.push.labels[*].threshold" — the historical behaviour and
    # the reason a workshop cam and a bird feeder had to share one
    # person threshold despite an order-of-magnitude difference in
    # subject distance. Resolution order (camera > adapted > global >
    # default) lives in app/app/thresholds; since THR-3 the Telegram
    # outbound path resolves through it, so this key is LIVE. The Netz
    # panel is its writer — a dragged vertex lands here.
    "push_thresholds": (dict, {}),
    # HYB-2 · TPU+CPU dual detection pass: "off" (default, single TPU
    # pass), "shadow" (CPU runs alongside, only agreement is recorded),
    # "merge" (both result lists are merged). Key landed by THR-1; the
    # detector wiring ships with HYB-2.
    "hybrid_mode": (str, "off"),
    # LEARN-1 · per-label suppression map. Key landed by THR-1; the
    # veto logic ships with LEARN-1.
    "label_veto": (dict, {}),
    # ── NETZ · the Erkennungsnetz's four per-camera keys ─────────────────
    # `role` decides whether the person safety floor guards the
    # automatic path on this camera; "security" is the default because
    # it is the direction that cannot cause a missed intruder.
    "role": (str, "security"),
    # {label: {E, ts, by}} — axes the operator dragged. Permanent; the
    # learner never writes a pinned axis.
    "net_pin": (dict, {}),
    # {label: {E, ts}} — what the nightly learner applied. Feeds the
    # ladder's `adapted` layer, which ranks below `camera`.
    "net_adapted": (dict, {}),
    # Per-camera master switch for the learner. Off = it proposes only.
    "net_auto": (bool, True),
    "zones": (list, []),
    "masks": (list, []),
    "whitelist_names": (list, []),
    # Where this camera burns its timestamp readout. The horizontal-
    # anomaly-band detector treats bands that fit entirely within
    # ``[y_pct - 2, y_pct + h_pct + 2]`` as the clock, not corruption.
    # Empty dict → detector defaults (y_pct=68, h_pct=6, matching the
    # Reolink CX810 strip the 2026-05-12 sunset test exposed). Opt out
    # entirely with ``{"enabled": false}``.
    "timestamp_overlay_zone": (dict, {}),
    # Per-camera streaming preferences. Currently carries a single
    # opt-out flag ``hls_enabled`` (default true) for the native HLS
    # live-view path; the MJPEG fallback always remains available.
    # A Pi-grade host can disable HLS on a noisy camera to keep the
    # CPU budget free.
    "streaming": (dict, {}),
    "timelapse": (dict, {}),
    # Per-camera weather opt-in + the sun_timelapse / event_timelapse
    # sub-blocks. Only the container is type-checked here; the nested
    # event_timelapse block is validated against WEATHER_EVENT_TL_SCHEMA
    # by the weather service when it reads the block (a settings.json
    # hand-edit is the realistic source of a bad value there, and that
    # path does not go through update_camera).
    "weather": (dict, {}),
    "schedule": (dict, {}),
    # Two independent schedules — one for notifications (Telegram/MQTT),
    # one for archival recording. Replaces the single 'schedule' dict's
    # actions={record,telegram,hard} pattern. Empty dict on a fresh
    # camera defaults to "always allowed" (the runtime treats missing
    # / disabled schedules as 24/7 active). _migrate_alerting_schedules
    # in settings_store derives both from the legacy schedule on first
    # load.
    "schedule_notify": (dict, {}),
    "schedule_record": (dict, {}),
    # Per-class notification cooldown — minimum seconds between two
    # successive pushes for the same label on the same camera. Empty
    # default falls back to per-class hardcoded fallbacks in the
    # runtime (bird/squirrel default to 300 s because flap-flap-flap
    # spams faster than humans can read; person/car default to 60 s).
    # 0 disables cooldown entirely for that class. Affects only push
    # notifications — recording / archiving is never gated by this.
    "notification_cooldown": (dict, {}),
    # ── Per-camera tracker overrides ─────────────────────────────────────
    # The same two-tier ByteTrack-style algorithm runs in BOTH the live
    # camera_runtime path AND the post-clip tracking_worker (see
    # tracker_core.py). 0.0 means "use the module default" from
    # tracker_core.TRACK_SPAWN_SCORE / TRACK_FLOOR_SCORE /
    # MISS_GRACE_DEFAULT_SECONDS.
    #
    #   track_spawn_min_score      — minimum confidence to START a new
    #                                track for this camera. Per-label
    #                                overrides (label_thresholds dict)
    #                                still apply on top in the live path.
    #   track_continue_min_score   — raw detector floor; scores between
    #                                this value and spawn are "tentative"
    #                                and may only EXTEND an existing
    #                                IoU-matched track.
    #   track_miss_grace_seconds   — how long an unmatched track may
    #                                survive before being closed. Both
    #                                callers turn this into a sample
    #                                count via their own cadence.
    #   track_postclip_precision   — sidecar-only sampling profile.
    #                                "standard" → 1 Hz across the clip
    #                                (current behaviour, default).
    #                                "precise"  → 2 Hz; same algorithm
    #                                but more samples for a richer
    #                                lightbox replay. No UI; power-user
    #                                tuning via settings.json.
    #   track_iou_match_threshold  — minimum predicted-bbox vs detection
    #                                IoU for a track to be CONTINUED
    #                                across frames. Lower = more
    #                                generous (one walking subject
    #                                stays one track even when the
    #                                detector wobbles); higher = stricter
    #                                (less likely to collapse two real
    #                                subjects together). 0.0 = use
    #                                tracker_core.IOU_MATCH_THRESHOLD.
    "track_spawn_min_score": (float, 0.0),
    "track_continue_min_score": (float, 0.0),
    "track_miss_grace_seconds": (float, 0.0),
    "track_postclip_precision": (str, "standard"),
    "track_iou_match_threshold": (float, 0.0),
    # J2b · how much of a smaller box must lie inside a tracked box
    # before it is treated as the SAME subject instead of a new one.
    # 0.0 = use the module default (SPAWN_BLOCK_CONTAIN).
    "track_block_contain": (float, 0.0),
    #   track_filter_ghosts        — L07. When True (default) the
    #                                post-clip tracking worker drops any
    #                                track whose best_score never reached
    #                                its per-label spawn threshold AND
    #                                was never confirmed by the
    #                                confirmation window. These "ghost"
    #                                tracks would otherwise paint a
    #                                permanent labelled bbox on a stone
    #                                or shadow in the saved event.
    #                                Set to False to keep ghosts for
    #                                debugging.
    "track_filter_ghosts": (bool, True),
    #   track_filter_splinters     — K5. When True (default) the
    #                                post-clip worker drops any track of
    #                                at most two observations whose box
    #                                is at least 2.5x shorter than an
    #                                established track of the SAME label
    #                                in the same clip. That is the
    #                                one-person-becomes-three case; the
    #                                ghost filter cannot see it because
    #                                these blips score ABOVE the spawn
    #                                threshold. Set to False on a camera
    #                                with real depth of field, where one
    #                                subject may legitimately be a
    #                                quarter the height of another.
    "track_filter_splinters": (bool, True),
    # ── Reolink-only · HTTP CGI port for image-mode override ─────────────
    # Most Reolink cams listen on plain HTTP/80, but the user may have
    # remapped that to e.g. 8000 when port-forwarding. Treated as 80 if
    # unset/zero. Only consumed by /api/cameras/<id>/reolink/image-mode;
    # the RTSP capture path is unaffected.
    "reolink_http_port": (int, 0),
    # ── User-facing identity colour override ─────────────────────────────
    # tx412 — optional per-camera hex colour ("#b48b6a"). When set this
    # beats the auto-tone the frontend's getCameraColor() derives from
    # the camera name via _CAM_ICON_TONES. Empty string = no override
    # (frontend falls back to the auto-tone). The frontend Color-Picker
    # in cam-edit's Allgemein tab writes here; the "Auto" button clears
    # it back to "".
    "color": (str, ""),
}

# ── Nested blocks ──────────────────────────────────────────────────────────────

# Legal values for cameras[i].weather.event_timelapse.prebuffer_mode.
#   off    — no pre-roll ring; forward-only capture.
#   armed  — ring spins only while the forecast shows elevated risk.
#   always — ring spins 24/7 while the camera is opted in.
EVENT_TL_PREBUFFER_MODES: frozenset[str] = frozenset({"off", "armed", "always"})

# cameras[i].weather.event_timelapse — section-style (all optional, only
# type-checked / coerced when present). Read by
# weather_service._event_tl_ring before the ring is sized, so a
# hand-edited settings.json carrying "prebuffer_min": "15" coerces
# instead of crashing the poll thread.
WEATHER_EVENT_TL_SCHEMA: dict = {
    "enabled": bool,
    "window_min": int,
    "interval_s": int,
    "fps": int,
    "prebuffer_min": int,
    "prebuffer_mode": str,
    "triggers": dict,
}


# ── Section schemas (for update_section; all fields optional) ──────────────────

SECTION_SCHEMAS: dict = {
    "app": {
        "name": str,
        "tagline": str,
        "logo": str,
        "theme": str,
    },
    "server": {
        "public_base_url": str,
        "default_discovery_subnet": str,
    },
    "telegram": {
        "enabled": bool,
        "token": str,
        "chat_id": str,
        # `format` is a legacy field still persisted in some installs.
        # `push` is the dict-shaped sub-config managed by the push system —
        # it carries its own nested defaults so we accept it as-is.
        "format": str,
        "push": dict,
    },
    "mqtt": {
        "enabled": bool,
        "host": str,
        "port": int,
        "username": str,
        "password": str,
        "base_topic": str,
    },
    "storage": {
        "retention_days": int,
        "media_limit_default": int,
        "auto_cleanup_enabled": bool,
        # CORP-2 · cap on retained corpus samples per label per day.
        # Key landed by THR-1; the pruning logic ships with CORP-2.
        "corpus_quota_per_label_day": int,
        # Kamera-Timelapses. 0 = nie löschen and is the shipped value —
        # `timelapse_retention.sweep_camera_timelapses` returns before it
        # computes a cutoff. Coerced like its siblings so the slider's
        # string value lands as an int.
        "retention_camera_timelapses_days": int,
        # Lifetime cap on confirmed video clips per bird species — see
        # settings/_consts.py::BIRD_SPECIES_VIDEO_CAP_DEFAULT.
        "bird_species_video_cap": int,
        # How many confirmed videos of a bird species are needed before
        # the Telegram question stops being forced through regardless
        # of budget — see settings/_consts.py::BIRD_SPECIES_ASK_UNTIL_DEFAULT.
        "bird_species_ask_until_count": int,
        # Per-species keep floor and weekly keep for the retention sweep
        # — see settings/_consts.py::BIRD_SPECIES_KEEP_CLIPS_DEFAULT.
        "bird_species_keep_clips": int,
        "bird_species_keep_every_days": int,
        # Shorter window for birds without a species — see
        # settings/_consts.py::UNNAMED_BIRD_RETENTION_DAYS_DEFAULT.
        "retention_unnamed_bird_days": int,
    },
    # Soft-delete grace period. `trash._grace_days` has always read this
    # key, but it was missing from the section schema, so an
    # update_section call carrying it was rejected and the 7-day default
    # was unreachable from anywhere but hand-editing settings.json.
    "trash": {
        "grace_days": int,
    },
    "ui": {
        "wizard_completed": bool,
    },
}
