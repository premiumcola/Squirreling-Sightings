"""Der Abgleich gegen den geparsten Hash-Index liefert genau das, was die
Schleife über alle Proben lieferte, die er ersetzt.

Die Schleife lief für jede erkannte Person und Katze in jedem Bild und
parste dabei jeden Hex-String neu. Der Index parst einmal und vergleicht
das ganze Feld auf einen Schlag. Dass er schneller ist, misst der Bench;
diese Datei hält fest, dass er dabei nichts anders entscheidet — auch
nicht bei Gleichstand, bei Altlast-Hashes und bei Einträgen, die sich
nicht parsen lassen.
"""

from __future__ import annotations

import json
import random

import numpy as np
import pytest

from app import cat_identity
from app.cat_identity import IdentityRegistry, hamming_hex, profile_samples, sample_hash


def _reference(registry: IdentityRegistry, h: str):
    """Die Schleife, wie sie vor dem Index in ``match_details`` stand."""
    best = None
    best_dist = 999
    for p in registry.data.get("profiles", []):
        for sample in profile_samples(p):
            other = sample_hash(sample, registry.region)
            if not other:
                continue
            try:
                d = hamming_hex(h, other)
            except Exception:
                continue
            if d < best_dist:
                best_dist = d
                best = p
    if best is not None and best_dist <= registry.threshold:
        return {
            "name": best.get("name"),
            "distance": best_dist,
            "whitelisted": bool(best.get("whitelisted", False)),
            "anonymous": bool(best.get("anonymous", False)),
            "notes": best.get("notes", ""),
        }
    return None


def _flip(value: int, rng: random.Random, bits: int) -> int:
    for pos in rng.sample(range(64), bits):
        value ^= 1 << pos
    return value


def _hex(value: int) -> str:
    return "{:016x}".format(value)


def _random_registry(rng: random.Random) -> dict:
    """Wenige Grund-Hashes mit kleinen Abweichungen — so liegen viele
    Proben gleich weit vom Suchhash weg, und der Gleichstand wird geprüft
    statt zufällig umgangen."""
    bases = [rng.getrandbits(64) for _ in range(4)]
    junk = ["", None, "zz", "0x", 17]
    profiles = []
    for n in range(12):
        samples = []
        for _ in range(rng.randint(0, 30)):
            full = _hex(_flip(rng.choice(bases), rng, rng.randint(0, 6)))
            head = _hex(_flip(rng.choice(bases), rng, rng.randint(0, 6)))
            hr = {"head": head} if rng.random() < 0.8 else {"head": rng.choice(junk)}
            samples.append({"h": full, "hr": hr, "relpath": "", "event_id": ""})
        if rng.random() < 0.3:
            samples.append({"h": rng.choice(["zz", "not-hex"]), "relpath": "", "event_id": ""})
        legacy = [_hex(_flip(rng.choice(bases), rng, 3)) for _ in range(rng.randint(0, 4))]
        profiles.append(
            {
                "name": "P{}".format(n),
                "whitelisted": rng.random() < 0.5,
                "anonymous": rng.random() < 0.5,
                "notes": "n{}".format(n),
                "samples": samples,
                "hashes": legacy,
            }
        )
    return {"profiles": profiles, "_bases": bases}


def _registry_from(tmp_path, data: dict, region: str, threshold: int) -> IdentityRegistry:
    path = tmp_path / "registry_{}_{}.json".format(region, threshold)
    path.write_text(json.dumps(data), encoding="utf-8")
    return IdentityRegistry(path, threshold=threshold, region=region)


def _query(monkeypatch, registry: IdentityRegistry, h: str):
    monkeypatch.setattr(cat_identity, "dhash_bgr", lambda _img: h)
    return registry.match_details(np.zeros((64, 64, 3), dtype=np.uint8))


@pytest.mark.parametrize("region", ["full", "head"])
@pytest.mark.parametrize("threshold", [10, 64])
@pytest.mark.parametrize("seed", range(6))
def test_index_decides_like_the_scan_it_replaces(tmp_path, monkeypatch, region, threshold, seed):
    rng = random.Random(seed)
    data = _random_registry(rng)
    bases = data.pop("_bases")
    registry = _registry_from(tmp_path, data, region, threshold)
    for _ in range(60):
        h = _hex(_flip(rng.choice(bases), rng, rng.randint(0, 12)))
        assert _query(monkeypatch, registry, h) == _reference(registry, h)


def test_equal_distance_goes_to_the_first_profile(tmp_path, monkeypatch):
    same = _hex(0x0F0F0F0F0F0F0F0F)
    data = {
        "profiles": [
            {"name": "erste", "samples": [{"h": same}]},
            {"name": "zweite", "samples": [{"h": same}]},
        ]
    }
    registry = _registry_from(tmp_path, data, "full", 10)
    assert _query(monkeypatch, registry, same)["name"] == "erste"


def test_hash_wider_than_64_bit_still_matches_exactly(tmp_path, monkeypatch):
    """Kein dHash dieses Codes ist breiter als 64 Bit — eine Datei kann es
    trotzdem enthalten. Dann rechnet der Index mit Python-Ganzzahlen."""
    data = {
        "profiles": [
            {"name": "breit", "samples": [{"h": "1" + "0" * 16}]},
            {"name": "negativ", "samples": [{"h": "-1f"}]},
            {"name": "normal", "samples": [{"h": _hex(3)}]},
        ]
    }
    registry = _registry_from(tmp_path, data, "full", 64)
    for value in (0, 3, 0xFFFF, (1 << 64) - 1):
        h = _hex(value)
        assert _query(monkeypatch, registry, h) == _reference(registry, h)


def test_empty_registry_matches_nothing(tmp_path, monkeypatch):
    registry = _registry_from(tmp_path, {"profiles": []}, "full", 64)
    assert _query(monkeypatch, registry, _hex(0)) is None


def _crop(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 255, size=(48, 32, 3), dtype=np.uint8)


def test_index_follows_every_change(tmp_path):
    """Jede Änderung muss den Index verwerfen — sonst hängt der Abgleich
    am Stand vor dem Anlegen, Umbenennen, Markieren oder Löschen."""
    registry = IdentityRegistry(tmp_path / "person_registry.json", threshold=0)
    first, second = _crop(1), _crop(2)
    assert registry.match_details(first) is None

    registry.register_crop("Anna", first)
    assert registry.match_details(first)["name"] == "Anna"

    registry.register_crop("Ben", second)
    assert registry.match_details(second)["name"] == "Ben"

    registry.set_profile_flags("Ben", whitelisted=True, notes="Nachbar")
    hit = registry.match_details(second)
    assert hit["whitelisted"] is True and hit["notes"] == "Nachbar"

    assert registry.rename_profile("Ben", "Anna")
    assert registry.match_details(second)["name"] == "Anna"

    assert registry.delete_profile("Anna")
    assert registry.match_details(first) is None
    assert registry.match_details(second) is None


def test_a_build_racing_a_change_does_not_keep_the_old_index(tmp_path, monkeypatch):
    """Ein Abgleich baut den Index, während eine Änderung speichert: der
    Index aus dem alten Stand darf danach nicht weiterleben."""
    registry = IdentityRegistry(tmp_path / "person_registry.json", threshold=0)
    real_index = cat_identity._HashIndex

    def build_then_change(profiles, region):
        index = real_index(profiles, region)
        monkeypatch.setattr(cat_identity, "_HashIndex", real_index)
        registry.register_crop("Anna", _crop(1))
        return index

    monkeypatch.setattr(cat_identity, "_HashIndex", build_then_change)
    assert registry.match_details(_crop(1)) is None
    assert registry.match_details(_crop(1))["name"] == "Anna"
