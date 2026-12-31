"""A services rebuild must not leak the previous MQTT client.

Traced leak: `server.rebuild_services()` did
`mqtt_service = MQTTService(cfg["mqtt"])` on every call. It runs on
every settings save, setup step, Coral model switch and the nightly
threshold run. With MQTT enabled each call started another paho
network thread (`loop_start`) and another broker connection, and none
of the old ones were ever stopped.
"""

from __future__ import annotations

import socket
import types

import pytest

from app import mqtt_service as mod
from app.mqtt_service import MQTTService, refresh_mqtt_service

_CFG = {"enabled": True, "host": "mqtt.lan", "port": 1883, "base_topic": "garden"}


class _FakeClient:
    instances: list = []

    def __init__(self, *_args):
        self.calls: list = []
        _FakeClient.instances.append(self)

    def username_pw_set(self, *_a):
        self.calls.append("auth")

    def connect_async(self, *_a):
        self.calls.append("connect_async")

    def loop_start(self):
        self.calls.append("loop_start")

    def disconnect(self):
        self.calls.append("disconnect")

    def loop_stop(self):
        self.calls.append("loop_stop")


@pytest.fixture
def fake_paho(monkeypatch):
    _FakeClient.instances = []
    fake = types.SimpleNamespace(
        Client=_FakeClient,
        CallbackAPIVersion=types.SimpleNamespace(VERSION2=2),
        MQTT_ERR_SUCCESS=0,
    )
    monkeypatch.setattr(mod, "mqtt", fake)
    return _FakeClient


def test_unchanged_config_keeps_the_live_client(fake_paho):
    first = refresh_mqtt_service(None, dict(_CFG))

    again = refresh_mqtt_service(first, dict(_CFG))

    assert again is first
    assert len(fake_paho.instances) == 1
    assert fake_paho.instances[0].calls == ["connect_async", "loop_start"]


def test_changed_config_closes_the_old_client_first(fake_paho):
    first = refresh_mqtt_service(None, dict(_CFG))

    second = refresh_mqtt_service(first, {**_CFG, "host": "broker.lan"})

    assert second is not first
    old, new = fake_paho.instances
    assert old.calls[-2:] == ["disconnect", "loop_stop"]
    assert new.calls == ["connect_async", "loop_start"]
    assert first.client is None and first.enabled is False
    first.publish("status/reload", {"t": 1})  # a straggler is a no-op


def test_turning_mqtt_off_stops_the_client(fake_paho):
    first = refresh_mqtt_service(None, dict(_CFG))

    off = refresh_mqtt_service(first, {"enabled": False})

    assert off.client is None
    assert fake_paho.instances[0].calls[-1] == "loop_stop"


def test_close_is_idempotent(fake_paho):
    svc = MQTTService(dict(_CFG))
    svc.close()
    svc.close()

    assert fake_paho.instances[0].calls.count("disconnect") == 1


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_a_real_paho_network_thread_ends_on_close():
    if mod.mqtt is None:
        pytest.skip("paho-mqtt not installed")
    # Refused connection: paho sits in its reconnect back-off loop,
    # the state every leaked client was in when the broker was down.
    svc = MQTTService({"enabled": True, "host": "127.0.0.1", "port": _closed_port()})
    thread = svc.client._thread
    assert thread is not None and thread.is_alive()

    svc.close()
    thread.join(timeout=10)

    assert not thread.is_alive()
