"""The camera watchdog runs every 60 s. It must write `system_state`
back only when a camera actually changed state.

Traced cost: `_job_watchdog` called `runtime_set("system_state", ...)`
on every tick. Each `runtime_set` is a full `SettingsStore.save()` —
json.dumps of the whole settings document, `.bak` → `.bak2` and
`settings.json` → `.bak` rotation, then an atomic write. With nothing
happening that is 1440 rewrites a day, and after two quiet minutes both
backups are byte-copies of the live file, so the 2-deep rotation no
longer holds anything older than the last minute.
"""

from __future__ import annotations

from app.telegram_bot import TelegramService


class _Rt:
    def __init__(self, status: str):
        self.state = status

    def status(self):
        return {"name": "Garten", "status": self.state}


def _service(settings_store, tmp_storage_root, runtimes):
    global_cfg = {"storage": {"root": str(tmp_storage_root)}, "cameras": []}
    svc = TelegramService(
        cfg={},  # enabled=False — no Bot, no network
        store=None,
        runtimes=runtimes,
        global_cfg=lambda: global_cfg,
        settings_store=settings_store,
    )
    svc.push_cfg = {"enabled": True, "system": {"enabled": True}}
    return svc


def _count_saves(settings_store, monkeypatch) -> list:
    calls: list = []
    real_save = settings_store.save

    def _save():
        calls.append(1)
        real_save()

    monkeypatch.setattr(settings_store, "save", _save)
    return calls


def test_a_quiet_tick_does_not_rewrite_settings(settings_store, tmp_storage_root, monkeypatch):
    rt = _Rt("active")
    svc = _service(settings_store, tmp_storage_root, {"cam_a": rt})
    svc._job_watchdog()  # first sight of cam_a seeds its entry
    saves = _count_saves(settings_store, monkeypatch)

    for _ in range(5):
        svc._job_watchdog()

    assert saves == []


def test_a_state_transition_is_persisted(settings_store, tmp_storage_root, monkeypatch):
    rt = _Rt("active")
    svc = _service(settings_store, tmp_storage_root, {"cam_a": rt})
    svc._job_watchdog()
    saves = _count_saves(settings_store, monkeypatch)

    rt.state = "error"
    svc._job_watchdog()

    assert len(saves) == 1
    assert settings_store.runtime_get("system_state")["cam_a"]["online"] is False


def test_a_new_camera_is_persisted_once(settings_store, tmp_storage_root, monkeypatch):
    saves = _count_saves(settings_store, monkeypatch)
    svc = _service(settings_store, tmp_storage_root, {"cam_a": _Rt("active")})

    svc._job_watchdog()
    svc._job_watchdog()

    assert len(saves) == 1
    assert settings_store.runtime_get("system_state")["cam_a"]["online"] is True
