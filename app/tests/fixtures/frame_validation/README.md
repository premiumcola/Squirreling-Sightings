# Frame validation fixtures

Ground-truth JPEGs for `test_frame_validation_fixtures.py` — the
parametrised regression suite for `app.frame_helpers.is_valid_frame`.

## Layout

```
fixtures/frame_validation/
├── corrupt/      # frames the validator MUST reject
│   └── *.jpg
└── clean/        # frames the validator MUST pass
    └── *.jpg
```

Each JPEG is hand-classified. Drop new frames into the right folder
and the parametrised test will pick them up automatically — no
glue code needed. The test runs the picker first
(`pick_profile_from_baseline([img])`) so the validator is called
with the same profile the production capture loop would have
chosen, mirroring the real call path.

## Adding new fixtures

1. Pull a frame from `<storage>/weather/<cam_id>/sunset_timelapse/_test_*_raw/`
   (test-mode raw frames) or from any `_rejected/<reason>/slot*.jpg`
   path under the same tree.
2. Verify by eye whether it is a corruption case or a genuine scene.
3. Drop it into `corrupt/` or `clean/`.
4. Run `pytest -q app/tests/test_frame_validation_fixtures.py` —
   any regression in `is_valid_frame` will fail this fixture next.

## Privacy note

These are real camera frames. The repo is public; the data owner
(repo maintainer) has accepted that these night IR frames showing
their own property are committed here. If a future fixture would
include identifiable people or readable plates, drop it.

## The corrupt/ frames

Two of the original 4K night frames from 2026-05-09, scaled to 1280x720:
one with a torn band through the middle, one with a torn band near the
bottom. They had been dropped two days later because four files of that
batch (00020, 00022, 00115, 00116) really were clean; the other ten were
not. The full set is still in git history at `60167e85`.

Dull daylight scenes are built synthetically in `test_dull_scene_frames.py`
instead of being added here: the privacy note above covers night IR
frames only.
