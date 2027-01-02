# CLAUDE.md

Operating manual for Claude Code in this repository. Read
top-to-bottom at session start; follow without prompting.

Hard rules (CRITICAL — never violate):
1. Never overwrite `storage/settings.json` — additive merges only.
2. `.gitignore` patterns may only be added, never removed.
3. No real credentials, IPs, or tokens in tracked files.
4. If the base is broken: stop and `git revert`, never build on top.

Everything else below.

## Project Overview

Squirreling · Sightings is a self-hosted IP camera monitoring system: motion detection,
Coral-TPU object recognition, bird/wildlife classifier cascade, Telegram
alerts, MQTT/Home Assistant bridge, and a web dashboard. Deployed via
Docker on Unraid or any Linux host.

## Working Style

- Work **fully autonomously** without back-and-forth — when something is
  unclear, pick the most reasonable option and continue.
- After each discrete task: a short summary of what was done.
- When "something is broken": check `git log` first, `git revert` if
  needed. Never stack further changes on a broken base.
- Commit messages: English, imperative, ≤ 60 chars, ONE line — no body,
  no bullet list. One commit per task.

## Git workflow

- **Never** combine `cd && git` in one command — keep the directory
  change and the git step separate:

```bash
  cd ~/projects/Squirreling-Sightings
  git add .
  git commit -m "fix: short description"
  git push origin main
```

- Always auto-commit + push without confirmation.
- Remote ist SSH (`git@github.com:premiumcola/…`) — der Key liegt im
  devbox-Container, kein Token nötig.

## Code quality

- No unused variables, no dead code, no commented-out blocks.
  Git history is the archive — don't leave corpses in source.
- Don't write parallel implementations. Before writing a new
  function, grep for similar existing ones:

      grep -rn "def <similar>" app/app/                # Python
      grep -rn "function <similar>\|const <similar>" \
        app/web/static/js/                              # JS

- Python: no `print()`, only `logging`. Tag conventions from
  `logging_setup.py` — `[boot]`, `[cam:<id>]`, `[det]`, `[tg]`,
  `[weather]`, `[storage]`, `[migration]`, `[timelapse]`,
  `[mqtt]`, `[heartbeat]`, `[scheduler]`, `[http]`. Every log
  line starts with one of these.
- Python logging uses lazy format args, never f-strings:
  `log.info("[tag] foo %s", value)` — NEVER
  `log.info(f"[tag] foo {value}")`.
- JavaScript: no `console.log()` in production code.
  `console.warn` and `console.error` are allowed for real
  diagnostics.
- Camera IDs only via `camera_id.build_camera_id` (Python) or
  `buildCameraId` (JS) — bit-for-bit mirrors.

## Linting (mechanical safety net)

Lint stack lives in `pyproject.toml`, `eslint.config.js`,
`.prettierrc.json`, `.pre-commit-config.yaml`,
`.github/workflows/lint.yml`. One-time setup:

    pip install -r app/requirements-dev.txt
    pre-commit install
    npm install

Local sweep over staged files before every commit:

    pre-commit run --all-files

CI gates (lint.yml) on push + pull_request:
- ruff check app/ --select F,E9,B904,B905,F401  — BLOCKING
- ruff format --check app/                       — currently
  non-blocking
- mypy app/app/                                  — currently
  non-blocking (warning collector)
- npx eslint app/web/static/js                   — BLOCKING for
  errors (warnings tolerated)
- pytest tests/  (from app/)                     — BLOCKING

If CI is red on main: revert or hotfix immediately. Never push
on top of a red main.

## Progress & output (keep the terminal readable)

The terminal window is small — long output buries what matters.

- After EACH task, ONE progress line. No prose, no restating the task:

      [A1.2] done · 1/5 closed · 4 open

- Per task, 1–2 sentences max on WHAT changed — no code dumps, no
  explanatory paragraphs in the terminal.
- If blocked on a question: leave the task open, name its code, one
  line on why (e.g. "A1.3 open — waiting on mockup sign-off"). Don't
  guess and don't silently skip.

## Pre-flight checks (before declaring done)

Every task ends with these commands run AND their exit codes
reported in the completion summary. A task is NOT done until
they're green (or any failure is explicitly justified):

    # Python lint — F/E9/B families must be clean
    ruff check app/ --select F,E9,B904,B905,F401

    # Python format — must match
    ruff format --check app/

    # Python tests — must all pass
    cd app && python3 -m pytest tests/ -q

    # JS lint — 0 errors (warnings tolerated)
    npx eslint app/web/static/js

    # Container boot — no traceback. Läuft NICHT im Checkout:
    # erst pushen, dann auf der Unraid-root-Shell
    #   docker compose pull && docker compose up -d
    #   docker logs squirreling-sightings --tail 50

Completion summary format (keep it short):

  Balance: 4/5 closed · open: A1.3 (waiting on mockup)
  - ruff: exit 0
  - ruff format: exit 0
  - pytest: <N> passed
  - eslint: 0 errors, 18 warnings
  - docker boot: clean, no traceback

First line is ALWAYS the balance (how many closed / open + the codes
of the open ones). Then the check block, one line per check with its
exit code / number. Never say "should work", "looks good", "probably
fine" — run the check, report the number.

## Refactor discipline

These two patterns cause repeat regressions. Read before
moving any code.

### JS: re-export does NOT bring a symbol into local scope

`export { x } from './mod.js'` only makes `x` visible to OTHER
importers. The current file does NOT have `x` in its scope. If
the file ALSO uses `x` locally, both statements are required:

    import { x } from './mod.js';   // local availability
    export { x };                   // re-export for callers

Or as two separate lines pointing at the same module — same
effect, more grep-friendly:

    import { x } from './mod.js';
    export { x } from './mod.js';

Before moving a function out of a file but leaving a back-
compat re-export, grep for local callsites:

    grep -n "\b<symbolName>\b" path/to/file.js

If any hit is NOT the export line, the import statement is
mandatory.

### Python: package conversion shifts every relative import

When `module.py` becomes `module/__init__.py`:

- Old  app/X/module.py  — `from ..Y` resolves to `app.Y`
- New  app/X/module/__init__.py  — `from ..Y` resolves to
  `app.X.Y` (probably wrong)

Audit every relative import after the conversion:

    grep -n "^from \.\." new_package/*.py

For each: ask where the target lives. Add a dot for every
level the package is now deeper than the original file.

Smoke test BEFORE declaring the conversion done:

    python3 -c "from app.app.<package> import *"

Must not raise. If it does, the dot-count is wrong somewhere.

## File & function size budgets

Modularize up front. The retroactive refactor of a 1800-line
file costs ten times more than splitting at 500 lines.

### Hard ceilings — split BEFORE crossing:

- Python file: 500 lines
- JavaScript file: 400 lines
- Python function/method: 80 lines
- JavaScript function: 60 lines
- Mixin with 8+ methods: split into multiple mixins

When an edit would push a file or function past a ceiling:

1. STOP. Do not add the new code first and split later.
2. Identify the natural seam (sub-step, helper, sub-concern).
3. Extract first, into a new module or function.
4. Then add the new code into the new location.

### Preferred package layouts

Python service module with multiple concerns:

    app/app/<service>/
    +-- __init__.py     - public re-exports only
    +-- _consts.py      - module-level constants
    +-- _helpers.py     - pure helper functions
    +-- _state.py       - dataclasses, state containers
    +-- _<concern>.py   - one file per orthogonal concern
    +-- _mixin.py       - thin mixin composing the others

JS feature module:

    app/web/static/js/<feature>/
    +-- index.js          - public API + composition + window.* bridges
    +-- _<sub>.js         - one file per UI sub-section
    +-- _helpers.js       - pure helpers

Underscore prefix = private to the package by convention.

### Before adding a new function

    grep -rn "def <similar_name>" app/app/
    grep -rn "function <similarName>\|const <similarName>" \
      app/web/static/js/

If a near-duplicate exists: use it, extend it, or refactor it.
NEVER write a parallel implementation.

## Error handling

- Two self-fix attempts before stopping.
- After three failed attempts: stop and explain. Show the exact
  error text, not a paraphrase.
- Cite the file:line of the failing assertion / exception, not
  just the test name.
- For settings/storage failures: take a backup of
  `storage/settings.json` BEFORE retrying. Recovery is cheap if
  the backup is on disk, expensive if not.

## Design principles

- Less text, more flat-design icons.
- Modern, refined, flat, clean — no colorful chaos.
- No duplications — every piece of info shown once.
- Buttons: never dark-on-dark.
- No thin border lines — depth via color contrast.
- Rounded corners everywhere (>= 8 px).
- Mobile-first: must look right on iPhone.

## iOS compatibility — check EVERY UI change

The single most recurring regression class. Every UI-touching
commit verifies:

- [ ] `dvh` not `vh` for full-height layouts
- [ ] Touch targets >= 44 x 44 px
- [ ] `@media (hover: hover)` guard for hover-only states
- [ ] `safe-area-inset-*` for notch + home indicator
- [ ] Input font-size >= 16 px (else iOS auto-zooms on focus)
- [ ] No `position: fixed` without `dvh` fallback (address-bar
      collapse jumps)
- [ ] Visual smoke at 430 px width (iPhone 15 Pro Max) AND
      744 px portrait (iPad mini 6). Smaller iPhones are no
      longer optimised (Roman, 31.12.2026).
- [ ] Swipe-to-dismiss on modals where it makes sense

Recurring root cause for Live-Pill / Live-Chrome layout bugs:
`margin-left: auto` + `inline-flex` interaction on iOS. If a
component has been patched more than twice for the same iOS
symptom: read ALL existing rules first, then rewrite from
scratch — don't patch a third time.

## Data protection (CRITICAL — repo is public)

`storage/settings.json` carries user data + credentials
(Telegram token, chat IDs, RTSP passwords). It is the most
regression-prone file in the project.

### Rules:
- NEVER write `settings.json` wholesale. Only additive merges
  via `setdefault()` or `update_section()`.
- Before any settings-touching change: take a backup —
  `cp storage/settings.json storage/settings.json.bak.<ts>`.
- Round-trip verify: load → modify → save → reload → diff. The
  modified fields must be the only difference.
- DOM-walk collectors on cam-edit forms: walk every input,
  build the payload from current form state. NEVER from
  in-memory JS cached state — that cache drifts.

### Public-repo audit before every push

    git ls-files | xargs grep -EnIH \
        -e 'rtsp://[^/]*:[^@]*@' \
        -e '\b(bot)?[0-9]{8,12}:[A-Za-z0-9_-]{30,}\b' \
        -e '"chat_id"\s*:\s*-?[0-9]{6,}' \
        -e '"token"\s*:\s*"[A-Za-z0-9_:-]{20,}"' \
        -e '\b(192\.168\.[0-9]+\.[0-9]+)\b' \
        -e '\b(10\.[0-9]+\.[0-9]+\.[0-9]+)\b' \
        -- ':!docs/screenshots' ':!*.svg' || echo "audit OK"

In docs use only RFC placeholders — `192.0.2.x`,
`198.51.100.x`, `203.0.113.x`, `2001:db8::*`, `<BOT_TOKEN>`,
`<CHAT_ID>`, `cam.lan`.

## Reading the LIVE box from the devbox

The devbox has no Docker CLI and cannot see `appdata` — but it is a
container on the SAME host as the app, so the running API answers over
the container's own default gateway. Verified: `/version.json` and
`/api/cameras` both return 200.

    python3 scripts/host_api.py /api/cameras
    python3 scripts/host_api.py '/api/cameras/<cam_id>/debug-snapshot?format=json'
    python3 scripts/host_api.py /api/status
    python3 scripts/host_api.py --post /api/debug/bundle

No address is written down anywhere: the helper reads the gateway from
`/proc/net/route` at call time. `SQ_HOST=<addr>` overrides it when the
app runs elsewhere.

USE THIS INSTEAD OF ASKING FOR A PASTE. Before this existed the only way
to get a state dump off the box was the operator copying an enormous
JSON document out of the browser — „Debug bitte irgendwie ablegen dass
du es hier am besten direkt selbst einlesen kannst ohne dass ichs
schicken muss den ewigen text!". A diagnosis that starts with "please
send me…" is now a diagnosis that could have started with a GET.

Two things it does NOT replace: the Unraid root shell is still the only
way to restart the container or read the raw files under
`storage/`, and `docker logs` is still host-side.

NEVER fetch `/api/settings/export` with this. It returns the Telegram
token, chat ids and RTSP passwords unredacted, and whatever this prints
lands in a transcript. The debug bundle is redacted; that endpoint is
not.

## Deployment (IMPORTANT — read before touching the container)

Seit 2026-08-25 läuft das Projekt auf dem **Unraid-Server**, nicht mehr
auf Docker Desktop. Es gibt keine Code-Mounts mehr — eine Änderung im
Checkout wirkt **nicht** auf den laufenden Container.

Drei Orte, drei verschiedene Shells:

| Was | Wo | Zugang |
|---|---|---|
| Dev-Checkout | `~/projects/Squirreling-Sightings` | devbox-Container, User `roman`, Port 2222 |
| Compose-Stack | `/mnt/cache-ssd/appdata/devbox-src/squirreling-sightings/docker-compose.yml` | Unraid-Host, **root**, Port 22 |
| Daten | `/mnt/cache-ssd/appdata/squirreling-sightings/{config,storage,models}` | Unraid-Host, root |

Der devbox-Container hat **kein Docker-CLI** und sieht `appdata`
**nicht**. Von dort aus lässt sich der Container weder neu starten noch
das Live-Storage lesen — dafür immer die Unraid-root-Shell.

**Der Deploy-Weg:**

```
Edit im Checkout  →  git push origin main
                  →  GitHub Actions baut ghcr.io/premiumcola/squirreling-sightings:latest
                  →  Watchtower zieht (alle 6 h)  ODER manuell auf dem Host:
```

```bash
# [UNRAID root]
cd /mnt/cache-ssd/appdata/devbox-src/squirreling-sightings
docker compose pull && docker compose up -d
docker logs squirreling-sightings --tail 50
```

`docker compose up --build` gibt es hier nicht — auf dem Server wird nie
gebaut. Ein `build:`-Key im Compose-File ist ein Fehler.

**Coral:** der Stick steckt am Host — `1a6e:089a` kalt, nach dem ersten
Firmware-Upload meldet er sich als `18d1:9302` neu an. Beide IDs sind
dasselbe Gerät; `lifecycle.classify_coral_usb()` kennt beide Zustände.
Die neue Gerätenummer ist der Haken: `devices:` im Compose legt Knoten
und cgroup-Regeln nur für die Geräte beim Containerstart an, der
umgemeldete Stick bleibt unsichtbar → `cpu_fallback` (31.12.2026). Darum
`/dev/bus/usb` als Volume plus `device_cgroup_rules: ["c 189:* rmw"]`.
Akut hilft `docker restart` (kein Recreate) — der Stick ist dann schon
initialisiert.

Das produktive Image ist **`ghcr.io/…:coral`** (`docker/Dockerfile.coral`,
Python 3.9 · tflite-runtime 2.5.0.post1 · echtes pycoral). Das ist kein
Rückfallweg, sondern der einzige Weg, der rechnet.

Der Grund, damit er nicht ein drittes Mal gesucht wird: das
Python-3.11-Standard-Image kann die TPU **nicht** benutzen. Tier 1
(pycoral) fällt aus, weil es kein cp311-Wheel gibt. Tier 1b
(`detectors/_edgetpu.py`, Delegate ohne pycoral) lädt zwar sauber und
öffnet das Gerät — scheitert aber beim ersten `invoke()` mit
`Node number N (EdgeTpuDelegateForCustomOp) failed to invoke`. Ursache
ist eine ABI-Drift: für Python 3.11 gibt es ausschließlich
`tflite-runtime==2.14.0`, und libedgetpu 16.0 ist gegen TFLite ~2.5–2.13
gebaut. Kein Pin löst das — 2.13 hat schlicht kein cp311-Wheel
(am 2026-08-28 auf dem Host verifiziert). Die Node-Nummer wechselt je
Modell (4 / 8 / 1 / 1), was den Fehler wie ein Modellproblem aussehen
lässt; er ist keins.

Auf dem `:coral`-Image laufen alle vier Modelle, gemessen 2026-08-28:

| Modell | Zeit |
|---|---|
| `mobilenet_v2_1.0_224_quant_edgetpu` | 4.1 ms |
| `inat_bird_quant_edgetpu` | 4.2 ms |
| `coco_ssd_mobilenet_v2_…_edgetpu` | 10.5 ms |
| `efficientdet_lite0_edgetpu` | 40.4 ms |

Diagnose bei Verdacht — `app/scripts/tpu_probe.py` im Container, **mit
gestoppter Live-Instanz**, da die TPU genau einen Besitzer hat.
Erkennbar im Log: `[det] Coral TPU aktiv …`. Greift die TPU nicht, steht
der Grund als WARNING davor — nie stillschweigend auf CPU zurückfallen
lassen.

## Local Development (without Docker)

```bash
cd app
pip install -r requirements.txt
python -m app.server
```
Flask server listens on port 8099.

## Configuration

Two layers:

1. **`config/config.yaml`** — read-only base. Defaults, storage paths,
   pipeline parameters, seed cams. Loaded by `config_loader.py` at
   startup.
2. **`storage/settings.json`** — GUI settings, written at runtime via
   `SettingsStore`. Seeded from `config.yaml` on first start, source
   of truth thereafter.

`SettingsStore.export_effective_config()` merges both layers and
returns the authoritative runtime config.

## Architecture · `app/app/`

77 Python files total — 22 top-level modules + five packages
(`routes/`, `detectors/`, `camera_runtime/`, `weather_service/`,
`telegram_bot/`). Full breakdown in `app/README.md`.

### Boot + HTTP

- **`server.py`** — Flask app + boot sequence (load config, build
  stores, `register_blueprints(app)`, `rebuild_services` /
  `rebuild_runtimes`, kick off migrations, heartbeat, shutdown hooks).
  No more `@app.route` definitions — every route lives in `routes/`.
- **`app_state.py`** — shared singletons (`store`, `settings`,
  `runtimes`, `mqtt_service`, `telegram_service`, `weather_service`,
  registries, builder). Every blueprint reads fresh per request.
- **`migrations.py`** — boot-only migration helpers
  (`migrate_timelapse_events`, `generate_missing_thumbnails`,
  `migrate_timelapse_to_eventstore`). Each runs in its own daemon
  thread.

### `routes/` · 14 blueprint modules + two `_*_helpers`

- **`bootstrap.py`** — `/`, `/media/<path>`, `/api/bootstrap`,
  `/api/config`, `/api/system`, `/api/status`, `/api/discover`,
  `/api/wizard/complete`, `/api/settings/{import,export}`.
- **`cameras.py`** — camera CRUD (`/api/cameras`,
  `/api/settings/{cameras,app,backups}`, probe / reload / merge /
  arm / restore).
- **`streams.py`** — snapshot JPEG + two MJPEG streams + per-cam
  status.
- **`media.py`** — `/api/media/*` (storage stats, rescan, fix-thumbs,
  purge-orphans, cleanup) + `/api/camera/<id>/media` +
  `/api/event/<id>`.
- **`events.py`** — event CRUD (single-delete, bulk-delete, confirm,
  labels, review).
- **`timeline_stats.py`** — `/api/timeline` +
  `/api/camera/<id>/stats_range`.
- **`timelapse.py`** — status, global save, per-cam build / list /
  delete / rolling.
- **`tracking.py`** — phase-1 object-tracking sidecar
  (`/api/tracking/*`).
- **`sichtungen.py`** — cat / person identity, achievements
  (`/api/{cats,persons,achievements,…}`).
- **`coral.py`** — Coral test panel (single, test images, 421-line
  test batch, model list + switch) + per-cam test detection.
- **`weather.py`** — weather sightings, sun times, recaps, status,
  history.
- **`telegram.py`** — polling status, test, per-cam test alert,
  system telegram health.
- **`admin.py`** — `/api/logs`, `/api/admin/timelapse/cleanup`,
  `/api/reload`.
- **`_camera_helpers.py`** + **`_coral_helpers.py`** — shared helpers
  (auto-detect, mask password, backup file list, TFLite filename
  heuristic).

### Camera pipeline + classifiers

- **`camera_runtime/`** — package (11 files). `RuntimeThread` per
  camera plus mixins for capture, motion, recording, zones,
  timelapse, lifecycle, status. 24-h reconnect counter per camera.
- **`detectors/`** — package (9 files). `CoralObjectDetector` →
  `BirdSpeciesClassifier` → `WildlifeClassifier` (each its own
  module); shared primitives in `_types.py` (detection + region
  filter), `_label_loader.py`, `_wildlife_rules.py`; `discovery.py`
  for auto-discovery, `draw.py` for the bbox-overlay renderer.
- **`detection_confirmer.py`** — two-frame confirmation against
  single-image false alarms.
- **`tracking_worker.py`** — background thread, writes
  `tracks.json` sidecars for lightbox bbox overlay; recent-failures
  ring for the UI.
- **`frame_helpers.py`** — `is_valid_frame` + `grab_valid_frame`
  retry.

### Services

- **`telegram_bot/`** + **`telegram_helpers.py`** — package (7
  files) with `TelegramService` and mixins for lifecycle, in/out,
  formatting; anchor-bubble edit-in-place, backoff polling, German
  labels.
- **`weather_service/`** — package (11 files). Open-Meteo polling,
  history, weather sightings, sun- / event-timelapse, recaps.
- **`mqtt_service.py`** — paho-mqtt wrapper with rate-limited
  logging on publish failures.

### Storage + config

- **`settings_store.py`** — source of truth for `settings.json`.
- **`storage.py`** — `EventStore`, per-cam event JSONs (atomic via
  `_atomic_write_text`).
- **`storage_migration.py`** — idempotent boot reconcile.
- **`camera_id.py`** — schema `manufacturer_model_name_iplastoctet`.
- **`schema.py`** — JSON-schema validation.
- **`config_loader.py`** — `config.yaml` loader.
- **`logging_setup.py`** — centralised logging, tag schema, ring
  buffer.

### Other

- **`discovery.py`** — two-phase subnet scan.
- **`event_logic.py`** — schedule + alarm profiles.
- **`cat_identity.py`** — histogram re-ID for cats / persons.
- **`reolink_api.py`** — Reolink-specific API helpers.
- **`css_builder.py`** — build helper that assembles `app.css` from
  `web/static/css/`.
- **`timelapse.py`** + **`timelapse_cleanup.py`** — daily MP4
  builder and frame-cleanup helper.

## Web Frontend · `app/web/`

SPA — `web/templates/index.html` + `web/static/app.js` + `app.css`.
Talks exclusively to `/api/*`. Key flows:

- Load → `GET /api/bootstrap` → wizard or dashboard.
- Wizard → `POST /api/wizard/complete`.
- Camera list → `GET /api/cameras` (snapshot URLs + zones).
- Save → `POST /api/settings/{cameras,app}` → server-internal
  `rebuild_runtimes()`.

## Storage layout

```
storage/
  settings.json                 # GUI source of truth
  settings.json.bak / .bak2     # 2-deep rotation
  settings.json.bak.<ts>        # migration-tagged backups
  weather_history.json          # Open-Meteo sliding history
  motion_detection/<cam_id>/<date>/<event_id>.{jpg,json,mp4}
  timelapse/<cam_id>/<date>.mp4
  timelapse_frames/<cam_id>/<profile>/<date>/<HHMMSS>.jpg
  weather/<cam_id>/             # weather clips
  logs/                         # *.log gitignored
  cat_registry.json             # gitignored
  person_registry.json          # gitignored
```

### Tell jFlow before the storage layout changes

jFlow copies `storage/` every night (Roman, 02.01.2027). Its job knows
the folders by name and stops when too many files vanish at once.

- BEFORE pushing one of these, send the jFlow session a message
  (SendMessage) with what changes and when:
  - a new, renamed or removed folder under `storage/`, or a moved path
  - a new or changed deletion rule or retention period
  - a one-time cleanup that removes many files
- The message informs, it does not ask for approval. Deleting still
  needs Roman's yes.
- Cloud sessions and subagents message nobody: put the change in the
  completion summary, so the main session can pass it on.

## Tests

```bash
cd app
python -m pytest tests/
```

Single file: `python -m pytest tests/test_camera_id.py -v`. Tests
are stub-based — no real Coral hardware, no real APIs. Fixtures use
RFC-5737 doc IPs (`192.0.2.x`).

**No temp files without guaranteed cleanup; tests use `tmp_path`.**
Tests take `tmp_path` / `tmp_path_factory` — never `tempfile.mkdtemp`,
`mkstemp` or `NamedTemporaryFile(delete=False)`, and never at import
time. App code creates temp files only inside `with` or `try/finally`
that removes them. Safety net: `tests/conftest.py::_contain_tempfile`
points `tempfile.tempdir` at pytest's basetemp (pytest keeps the last
3 runs). Background: on 2026-10-02 the devbox's shared /tmp held
346 507 never-removed `tmp*` entries (18 GB) and was filling the Unraid
docker.img.

## Maintenance

```powershell
# Monthly:
docker builder prune -f --filter "until=168h"
docker image prune -f
```

## Known Limitations (by design)

- No true 5-second clip recording for Telegram on every event
  (snapshots + on-demand recording instead).
- Zone / mask editor stores simple polygons; no point-drag in UI.
- No pagination in the event archive on very large media libraries.
- Person / cat identity is a histogram match, not neural re-ID.